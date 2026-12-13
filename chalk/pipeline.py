"""End-to-end project workflows shared by the CLI and the Streamlit UI.

Each function here is one instructor-visible step — extract, save after
review, preview a rollover, confirm it, export — composed from the
lower-level feature modules and always operating on a ProjectPaths. The
UI and CLI call these and nothing lower, so both front ends log the same
metrics events and write the same files (PRD section 7: "the UI calls the
same functions the CLI does").
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import tempfile
from dataclasses import dataclass
from pathlib import Path

from docx import Document

from chalk import costs, metrics
from chalk.archiving import replace_files
from chalk.calendar_data import find_term, load_calendars
from chalk.canvas_export import render_canvas_html, write_canvas_html
from chalk.config import load_config
from chalk.course_brief import render_course_brief, write_course_brief
from chalk.errors import (
    ChalkError,
    ExtractionError,
    FileAccessError,
    ProjectError,
    TermNotInCalendarError,
)
from chalk.extractors import extract_course
from chalk.extractors._front_matter import extract_front_matter
from chalk.extractors.consistency import ConsistencyResult
from chalk.extractors.docx_extractor import read_term
from chalk.extractors.meetings import week_count
from chalk.extractors.undated_schedule import (
    date_undated_schedule,
    default_week1,
    syllabus_lists_breaks,
)
from chalk.file_access import ensure_readable
from chalk.generation.engine import current_env
from chalk.models import CourseData, CourseInfo
from chalk.pdf_import import (
    PdfReadMethod,
    converted_docx_name,
    is_converted_from_pdf,
    original_pdf_name,
)
from chalk.pdf_import.ai_reader import AiReading, ask_ai_to_read, blocks_from_reply
from chalk.pdf_import.blocks import blocks_as_text
from chalk.pdf_import.docx_writer import write_docx
from chalk.pdf_import.layout import read_pdf_blocks
from chalk.progress import CHARS_PER_TOKEN, ProgressCallback, report, within, writing_progress
from chalk.project import ProjectPaths, copy_into_source, course_json_text, load_course
from chalk.rollover.class_details import (
    TextChange,
    change_flags,
    class_detail_changes,
    document_lines,
    keep_found,
    mentions_flag,
    other_time_mentions,
    updated_course_details,
)
from chalk.rollover.docx_rollover import write_rolled_over_docx
from chalk.rollover.holiday_mentions import stale_holiday_flag
from chalk.rollover.markdown_rollover import write_rolled_over_markdown
from chalk.rollover.meeting_days import meeting_days_changed_flag, parse_meeting_days
from chalk.rollover.pdf_rollover import PdfRolloverError, keeps_pdf_layout, write_rolled_over_pdf
from chalk.rollover.preview import RolloverPreview, roll_over_course
from chalk.rollover.season_change import is_season_change

# The metrics/report label for an AI read of a PDF syllabus.
PDF_READING_CONTENT_TYPE = "pdf_syllabus_reading"
# Measured on an 11-page syllabus (~2,800 characters of text per page):
# the page's text goes in once and comes back out as JSON, plus the
# model's thinking. Only used for the "about $X per page" hint.
_AI_READING_INPUT_TOKENS_PER_PAGE = 800
_AI_READING_OUTPUT_TOKENS_PER_PAGE = 1200
# The share of an AI read's progress bar that reading the PDF's own pages fills.
_AI_READ_PAGES_SHARE = 0.15


@dataclass(frozen=True)
class RolloverPlan:
    """Everything the instructor reviews before confirming a rollover —
    nothing in here has been written to disk yet."""

    original: CourseData
    rolled_over: CourseData
    preview: RolloverPreview
    files_to_write: list[Path]
    # The class time and location, changed everywhere the syllabus repeats
    # them (chalk/rollover/class_details.py).
    text_changes: tuple[TextChange, ...] = ()


# ---- Extraction --------------------------------------------------------------


def extract_syllabus(
    paths: ProjectPaths,
    syllabus_path,
    *,
    schedule_table_index: int | None = None,
    pdf_method: PdfReadMethod = "local",
    pdf_conversion: PdfConversion | None = None,
) -> tuple[CourseData, ConsistencyResult]:
    """Extract a syllabus and copy it into source/.

    A PDF is first converted to Word (convert_pdf_syllabus, read the way
    `pdf_method` says) and the Word file is what's extracted and stored.
    Pass `pdf_conversion` instead to reuse an earlier conversion — e.g.
    when the instructor picks a schedule table, so an AI read isn't paid
    for twice.

    Does NOT save course.json — the instructor reviews the result first
    (and decides what to do about a failed consistency check), then calls
    save_reviewed_course(). Failures are logged as `extraction_error`
    events and re-raised for the caller to show.
    """
    syllabus_path = Path(syllabus_path)
    if pdf_conversion is None and syllabus_path.suffix.lower() == ".pdf":
        pdf_conversion = convert_pdf_syllabus(paths, syllabus_path, method=pdf_method)
    pdf_details = {}
    if pdf_conversion is not None:
        syllabus_path = pdf_conversion.docx_path
        pdf_details = {"filename": pdf_conversion.pdf_name, "pdf_method": pdf_conversion.method}
    try:
        course_data, consistency = extract_course(
            syllabus_path, eval_log_path=paths.eval_log, schedule_table_index=schedule_table_index
        )
        if course_data.course.undated_schedule:
            calendars = load_calendars(paths.calendars_json)
            course_data = date_undated_schedule(
                course_data,
                default_week1(course_data.course, calendars),
                calendars,
                skip_breaks=syllabus_lists_breaks(course_data),
            )
    except ChalkError as exc:
        metrics.append_event(
            paths.eval_log,
            "extraction_error",
            {"error_type": type(exc).__name__, "filename": syllabus_path.name, **pdf_details},
        )
        raise

    stored = copy_into_source(paths, syllabus_path)
    if pdf_conversion is not None and pdf_conversion.pdf_path is not None:
        _keep_original_pdf(paths, pdf_conversion.pdf_path)
    previous = load_course(paths)
    course_data = course_data.model_copy(
        update={
            "course": course_data.course.model_copy(
                update={"source_file": stored.relative_to(paths.root).as_posix()}
            ),
            "source_materials": previous.source_materials if previous else [],
        }
    )

    metrics.append_event(
        paths.eval_log,
        "extraction",
        {
            "filename": syllabus_path.name,
            "source_format": course_data.course.source_format,
            "duration_weeks": course_data.course.duration_weeks,
            "week_rows": len(course_data.weeks),
            **pdf_details,
        },
    )
    return course_data, consistency


@dataclass(frozen=True)
class PdfConversion:
    """A PDF syllabus read into a Word file (in a private temp folder until
    extraction copies it into source/). `cost_usd` is None for a local
    read, or for an AI read with a model that has no cost rate."""

    pdf_name: str
    docx_path: Path
    method: PdfReadMethod
    cost_usd: float | None = None
    pdf_path: Path | None = None  # the PDF as uploaded, kept for rollover


def convert_pdf_syllabus(
    paths: ProjectPaths,
    pdf_path,
    *,
    method: PdfReadMethod = "local",
    on_progress: ProgressCallback | None = None,
) -> PdfConversion:
    """Read a PDF syllabus into "<name> (from PDF).docx". An AI read logs
    a `generation` event (tokens and cost, never content) so it counts
    toward the project's AI cost. Failures are logged as
    `extraction_error` events and re-raised. `on_progress` follows
    chalk/progress.py; only an AI read reports a fraction."""
    pdf_path = Path(pdf_path)
    try:
        # An AI read spends most of its time on the AI's reply, so its pages
        # fill only the first part of the bar.
        pages_share = _AI_READ_PAGES_SHARE if method == "ai" else 1.0
        blocks = read_pdf_blocks(pdf_path, on_progress=within(on_progress, 0.0, pages_share))
        cost = None
        if method == "ai":
            report(on_progress, pages_share, "Waiting for the AI to start reading")
            on_text = writing_progress(
                within(on_progress, pages_share, 1.0), expected_ai_reading_tokens(blocks)
            )
            reading = ask_ai_to_read(blocks, on_text=on_text)
            if reading.replies:  # paid for even if it can't be used
                cost = _log_ai_reading(paths, pdf_path, reading)
            if reading.error is not None:
                raise reading.error
            blocks = blocks_from_reply(reading)
    except ChalkError as exc:
        metrics.append_event(
            paths.eval_log,
            "extraction_error",
            {"error_type": type(exc).__name__, "filename": pdf_path.name, "pdf_method": method},
        )
        raise
    docx_path = Path(tempfile.mkdtemp(prefix="chalk-pdf-")) / converted_docx_name(pdf_path)
    return PdfConversion(pdf_path.name, write_docx(blocks, docx_path), method, cost, pdf_path)


def _keep_original_pdf(paths: ProjectPaths, pdf_path: Path) -> None:
    """Copy the uploaded PDF into source/original/, so rollover can write
    a copy of it with only the dates changed."""
    if pdf_path.is_file():
        copy_into_source(paths, pdf_path, folder=paths.original_pdfs_dir)


def expected_ai_reading_tokens(blocks: list) -> int:
    """How long the AI's structured reply should be, for the progress bar:
    the syllabus text in tokens, scaled by the same output-to-input ratio
    as the per-page cost estimate (the reply is the text again, as JSON)."""
    input_tokens = len(blocks_as_text(blocks)) / CHARS_PER_TOKEN
    return int(input_tokens * _AI_READING_OUTPUT_TOKENS_PER_PAGE / _AI_READING_INPUT_TOKENS_PER_PAGE)


def estimate_ai_reading_cost_per_page(paths: ProjectPaths) -> float | None:
    """Rough cost of reading one PDF page with AI, shown before the
    instructor picks a reader. None when the model has no cost rate."""
    rate = costs.rate_for(load_config(paths.config_json), current_env())
    return costs.cost_usd(rate, _AI_READING_INPUT_TOKENS_PER_PAGE, _AI_READING_OUTPUT_TOKENS_PER_PAGE)


def _log_ai_reading(paths: ProjectPaths, pdf_path: Path, reading: AiReading) -> float | None:
    env = current_env()
    cost = costs.cost_usd(
        costs.rate_for(load_config(paths.config_json), env),
        reading.input_tokens,
        reading.output_tokens,
    )
    metrics.append_event(
        paths.eval_log,
        "generation",
        {
            "content_type": PDF_READING_CONTENT_TYPE,
            "week_number": None,
            "output_file": f"source/{converted_docx_name(pdf_path)}",
            "provider": env["LLM_PROVIDER"],
            "model": env["LLM_MODEL"] or "unknown model",
            "input_tokens": reading.input_tokens,
            "output_tokens": reading.output_tokens,
            "cost_usd": cost,
            "source_file_count": 0,
        },
    )
    return cost


def save_reviewed_course(paths: ProjectPaths, course_data: CourseData) -> list[Path]:
    """Save course.json after review and regenerate the course brief
    (F-04 runs automatically after every extraction)."""
    replace_files(
        {paths.course_json: course_json_text(course_data), paths.course_brief: render_course_brief(course_data)},
        eval_log_path=paths.eval_log,
    )
    return [paths.course_json, paths.course_brief]


# ---- Rollover ------------------------------------------------------------------


def preview_rollover(
    paths: ProjectPaths,
    course_data: CourseData,
    target_term: str,
    *,
    target_duration_weeks: int | None = None,
    manual_week1_date: dt.date | None = None,
    llm_generate_topics: bool = True,
    meeting_days: tuple[int, ...] = (),
    breaks_not_observed: frozenset[str] = frozenset(),
    class_time: str | None = None,
    location: str | None = None,
    on_progress: ProgressCallback | None = None,
) -> RolloverPlan:
    """Compute a rollover without writing anything. `on_progress` follows
    chalk/progress.py.

    `class_time` and `location` are the new term's (None: leave them as
    they are); the old ones are changed wherever the syllabus repeats them.

    Raises TermNotInCalendarError if `target_term` isn't in the project's
    calendars.json and no manual Week 1 date was given — the caller then
    asks for one and calls again.
    """
    calendars = load_calendars(paths.calendars_json)
    if find_term(calendars, target_term) is None and manual_week1_date is None:
        raise TermNotInCalendarError()

    rolled_over, preview = roll_over_course(
        course_data,
        target_term=target_term,
        calendars=calendars,
        target_duration_weeks=target_duration_weeks,
        manual_week1_date=manual_week1_date,
        llm_generate_topics=llm_generate_topics,
        meeting_days=meeting_days,
        breaks_not_observed=breaks_not_observed,
        on_progress=on_progress,
    )
    asks_details = class_time is not None or location is not None
    season_changed = is_season_change(course_data.course.term, target_term)
    lines = _syllabus_lines(paths, course_data) if asks_details or season_changed else []
    as_written = _details_as_written(course_data.course, lines)
    text_changes, class_notes = class_detail_changes(as_written, class_time, location)
    text_changes, missing_notes = keep_found(text_changes, lines)
    details = updated_course_details(course_data.course, class_time, location)
    if details:
        rolled_over = rolled_over.model_copy(update={"course": rolled_over.course.model_copy(update=details)})
    files_to_write = [
        paths.syllabus_output(course_data.course.source_format),
        paths.canvas_html,
        paths.course_brief,
    ]
    flags = [_duration_mismatch_flag(course_data, rolled_over.course.duration_weeks)]
    flags += change_flags(text_changes) + class_notes + missing_notes
    if class_time is not None:
        flags.append(mentions_flag(other_time_mentions(lines, text_changes, as_written)))
    if season_changed:
        flags.append(stale_holiday_flag(lines, course_data, target_term, calendars))
    if is_converted_from_pdf(course_data.course.source_file):
        pdf_flag = _pdf_copy_flag(paths, course_data, rolled_over)
        if pdf_flag is None:
            files_to_write.insert(1, paths.syllabus_output("pdf"))
        flags.append(pdf_flag)
    flags = [flag for flag in flags if flag]
    earlier = [flag for flag in preview.general_flags if not _days_now_match(flag, course_data, meeting_days, class_time)]
    preview = dataclasses.replace(preview, general_flags=[*flags, *earlier])

    return RolloverPlan(
        original=course_data,
        rolled_over=rolled_over,
        preview=preview,
        files_to_write=files_to_write,
        text_changes=tuple(text_changes),
    )


def _days_now_match(flag: str, course_data: CourseData, meeting_days: tuple[int, ...], class_time: str | None) -> bool:
    """Whether `flag` is the "update the class days and time" warning, made
    moot by a new class time on the days picked (Dec 9 UAT: Dave typed a
    Wednesday time for Wednesday and was still told to update it)."""
    stale = meeting_days_changed_flag(course_data.course.meeting_pattern, meeting_days)
    return flag == stale and bool(class_time) and set(parse_meeting_days(class_time)) == set(meeting_days)


def _details_as_written(course: CourseInfo, lines: list[str]) -> CourseInfo:
    """The course with its class time and location as the syllabus being
    rewritten says them. Every rollover starts from the original syllabus,
    but course.json holds the last rollover's (Dec 9 UAT: a second
    rollover looked for "TBA", found nothing, and kept last term's room).
    The syllabus's own text comes first; then what was saved on Review."""
    if not lines:
        return course
    try:
        read = extract_front_matter(lines)
    except ExtractionError:
        read = {}
    text = "\n".join(lines)
    updates = {}
    for field in ("meeting_pattern", "location"):
        candidates = (read.get(field) or "", getattr(course, field))
        written = next((value for value in candidates if value.strip() and value.strip() in text), None)
        if written is not None:
            updates[field] = written
    return course.model_copy(update=updates)


def _syllabus_lines(paths: ProjectPaths, course_data: CourseData) -> list[str]:
    """The syllabus's text, line by line, to look for other mentions of a
    class time; empty if the file is gone (confirming says so)."""
    try:
        source = _resolve_source_file(paths, course_data)
        if course_data.course.source_format == "word":
            return document_lines(Document(str(source)))
        return source.read_text(encoding="utf-8").splitlines()
    except FileAccessError:
        raise  # it's there but can't be read now; the preview would wrongly say nothing was found
    except (ChalkError, OSError, ValueError):
        return []


def _pdf_copy_flag(paths: ProjectPaths, course_data: CourseData, rolled_over: CourseData) -> str | None:
    """Why a PDF syllabus's rollover can't include a PDF copy with the
    original's layout, or None if it can."""
    if not _original_pdf(paths, course_data).is_file():
        return (
            "This syllabus was uploaded as a PDF before Chalk kept a copy of the PDF, so the "
            "rollover is a Word file only. Upload the PDF again to also get a PDF that keeps "
            "its original layout."
        )
    if not keeps_pdf_layout(course_data, rolled_over):
        return (
            "Weeks or breaks change places in the new term (or are added or removed), which "
            "a PDF can't do, so the rollover is a Word file only (syllabus.docx)."
        )
    return None


def _original_pdf(paths: ProjectPaths, course_data: CourseData) -> Path:
    """The kept PDF, matched without regard to case ("Syllabus.PDF")."""
    expected = paths.original_pdfs_dir / original_pdf_name(course_data.course.source_file)
    if paths.original_pdfs_dir.is_dir():
        for candidate in paths.original_pdfs_dir.iterdir():
            if candidate.is_file() and candidate.name.lower() == expected.name.lower():
                return candidate
    return expected


def missing_pdf_note(plan: RolloverPlan, written: list[Path]) -> str | None:
    """A note for the instructor when a planned PDF copy wasn't written
    (confirm_rollover keeps the Word file and skips the PDF if it can't
    change every date in it exactly)."""
    missing = [path for path in plan.files_to_write if path.suffix == ".pdf" and path not in written]
    if not missing:
        return None
    return (
        "Chalk couldn't change every date in the PDF exactly, so it didn't write syllabus.pdf. "
        "The Word file (syllabus.docx) has the full rollover."
    )


def confirm_rollover(paths: ProjectPaths, plan: RolloverPlan) -> list[Path]:
    """Write every file in the plan (archiving previous versions), save
    the rolled-over course.json, and log a `rollover` event. The files are
    made in a private temp folder first and then all replaced together, so
    one that's open in Word or held by OneDrive never leaves the course
    half in the new term."""
    source_syllabus = _resolve_source_file(paths, plan.original)
    syllabus_output = plan.files_to_write[0]
    writer = (
        write_rolled_over_docx
        if plan.original.course.source_format == "word"
        else write_rolled_over_markdown
    )
    with tempfile.TemporaryDirectory(prefix="chalk-rollover-") as scratch:
        syllabus_draft = Path(scratch) / syllabus_output.name
        writer(source_syllabus, plan.rolled_over, syllabus_draft, text_changes=list(plan.text_changes))
        pdf_draft = _write_pdf_copy(paths, plan, source_syllabus, syllabus_draft, Path(scratch))
        contents = {syllabus_output: syllabus_draft.read_bytes()}
        if pdf_draft is not None:
            contents[paths.syllabus_output("pdf")] = pdf_draft.read_bytes()
    contents[paths.canvas_html] = render_canvas_html(plan.rolled_over)
    contents[paths.course_brief] = render_course_brief(plan.rolled_over)
    contents[paths.course_json] = course_json_text(plan.rolled_over)
    replace_files(contents, eval_log_path=paths.eval_log)
    written = list(contents)

    preview = plan.preview
    metrics.append_event(
        paths.eval_log,
        "rollover",
        {
            "source_term": preview.source_term,
            "target_term": preview.target_term,
            "source_duration_weeks": preview.source_duration_weeks,
            "target_duration_weeks": preview.target_duration_weeks,
            "flag_count": len(preview.general_flags)
            + sum(len(change.flags) for change in preview.week_changes),
            **({"pdf_copy": "written" if pdf_draft else "skipped"} if _plans_pdf(paths, plan) else {}),
        },
    )
    return written


def _plans_pdf(paths: ProjectPaths, plan: RolloverPlan) -> bool:
    return paths.syllabus_output("pdf") in plan.files_to_write


def _write_pdf_copy(
    paths: ProjectPaths, plan: RolloverPlan, source_docx: Path, rolled_docx: Path, folder: Path
) -> Path | None:
    """Write the PDF copy the plan lists into `folder`, or None if it can't
    be done exactly (the Word file has the full rollover either way)."""
    if not _plans_pdf(paths, plan):
        return None
    original = _original_pdf(paths, plan.original)
    if original.is_file():
        ensure_readable(original)  # held for now isn't "can't be done"
    try:
        return write_rolled_over_pdf(
            original,
            source_docx,
            rolled_docx,
            folder / paths.syllabus_output("pdf").name,
            old_term=read_term(source_docx) or plan.original.course.term,
            new_term=plan.rolled_over.course.term,
        )
    except PdfRolloverError:
        return None


def _duration_mismatch_flag(course_data: CourseData, target_weeks: int) -> str | None:
    """PRD section 7.3's duration-mismatch check, surfaced as a preview
    flag rather than a hard stop: the extractor always sets duration_weeks
    to the schedule's week count, so a mismatch means the instructor
    changed it on purpose — the documented way to lengthen or shorten a
    course (section 6.2). See DECISIONS.md."""
    schedule_weeks = week_count(course_data.weeks)
    if schedule_weeks == course_data.course.duration_weeks:
        return None
    return (
        f"The course has {schedule_weeks} weeks in the schedule but duration_weeks says "
        f"{course_data.course.duration_weeks}. The rolled-over schedule will have "
        f"{target_weeks} weeks — check the added or removed weeks before confirming."
    )


def _resolve_source_file(paths: ProjectPaths, course_data: CourseData) -> Path:
    source_file = Path(course_data.course.source_file)
    if not source_file.is_absolute():
        source_file = paths.root / source_file
    if not source_file.is_file():
        raise ProjectError(
            f"The original syllabus ({course_data.course.source_file}) is missing, so the "
            "rolled-over copy can't be written. Re-extract the syllabus and try again."
        )
    ensure_readable(source_file)
    return source_file


# ---- Export ----------------------------------------------------------------------


def export_outputs(paths: ProjectPaths, course_data: CourseData) -> list[Path]:
    """Regenerate the zero-cost derived outputs (Canvas HTML, course
    brief) from the current course.json — available any time (F-03)."""
    return [
        write_canvas_html(course_data, paths.canvas_html, eval_log_path=paths.eval_log),
        write_course_brief(course_data, paths.course_brief, eval_log_path=paths.eval_log),
    ]
