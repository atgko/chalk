"""Course project workspace (F-06): directory layout, `init`, `add`,
course.json load/save, and `status`.

A course project is a plain directory (PRD section 5.1). `ProjectPaths`
is the one place that knows where each file in it lives, so neither the
CLI nor the Streamlit UI ever builds a project path by hand.

Feature workflows that span several of these pieces (extract -> review ->
save, rollover preview -> confirm) live in chalk.pipeline.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from chalk import branding, metrics
from chalk.archiving import replace_file
from chalk.errors import ProjectError
from chalk.file_access import ensure_readable, read_text
from chalk.models import CourseData, SourceMaterialRef

RESOURCES_DIR = Path(__file__).resolve().parent.parent / "resources"

SOURCE_SUFFIXES = (".pdf", ".docx", ".pptx", ".md", ".txt")
# PowerPoint 97-2003: binary, so not readable without PowerPoint; refused with how to convert it.
OLD_POWERPOINT_SUFFIX = ".ppt"
# One per generated content type (chalk/generation/specs.py; a test checks they match).
OUTPUT_SUBDIRS = ("quizzes", "discussions", "assignments", "rubrics", "summaries", "slides")

_PROJECT_GITIGNORE = ".env\n"


@dataclass(frozen=True)
class ProjectPaths:
    """Where everything lives in a course project folder (PRD section 5.1),
    so no other module builds these paths itself."""
    root: Path

    @property
    def course_json(self) -> Path:
        return self.root / "course.json"

    @property
    def config_json(self) -> Path:
        return self.root / "config.json"

    @property
    def env(self) -> Path:
        return self.root / ".env"

    @property
    def source_dir(self) -> Path:
        return self.root / "source"

    @property
    def outputs_dir(self) -> Path:
        return self.root / "outputs"

    @property
    def drafts_dir(self) -> Path:
        """Chalk's working copy of each generated draft, as Markdown: what
        the Drafts tab shows and re-exports. The instructor's files (Word,
        PDF) go in outputs/; Markdown there only if they ask for it."""
        return self.root / "drafts"

    @property
    def prompts_dir(self) -> Path:
        return self.root / "prompts"

    @property
    def calendars_json(self) -> Path:
        return self.root / "data" / "calendars.json"

    @property
    def eval_log(self) -> Path:
        return self.root / "eval-log.json"

    @property
    def readme(self) -> Path:
        return self.root / "README.md"

    @property
    def canvas_html(self) -> Path:
        return self.outputs_dir / "canvas.html"

    @property
    def course_brief(self) -> Path:
        return self.outputs_dir / "course-brief.md"

    @property
    def original_pdfs_dir(self) -> Path:
        """PDF syllabi as uploaded, kept so rollover can write a copy that
        looks like the original. A subfolder of source/, so they aren't
        listed as source materials."""
        return self.source_dir / "original"

    def syllabus_output(self, source_format: str) -> Path:
        suffix = {"word": ".docx", "pdf": ".pdf"}.get(source_format, ".md")
        return self.outputs_dir / f"syllabus{suffix}"


@dataclass(frozen=True)
class ProjectStatus:
    """A project's state for `toolkit.py status`."""
    name: str
    course: CourseData | None
    source_files: list[str]
    output_counts: dict[str, int]
    total_cost_usd: float
    rollover_count: int
    extraction_error_count: int
    consistency_failures: int


# ---- init / open ---------------------------------------------------------


def init_project(parent_dir, name: str, *, resources_dir: Path = RESOURCES_DIR) -> ProjectPaths:
    """Create a fresh course project at `parent_dir/name` with the full
    section 5.1 layout, seeded from the toolkit's bundled resources."""
    name = name.strip()
    if not name or any(sep in name for sep in ("/", "\\")) or name in (".", ".."):
        raise ProjectError(f"'{name}' isn't a usable project name. Use something like IS-6640-Fall-2027.")

    paths = ProjectPaths(Path(parent_dir) / name)
    if paths.root.exists() and any(paths.root.iterdir()):
        raise ProjectError(f"A folder named '{name}' already exists here and isn't empty. Pick another name.")

    try:
        _write_new_project(paths, name, resources_dir)
    except OSError as exc:
        # It was missing or empty before, so nothing of the instructor's is removed.
        shutil.rmtree(paths.root, ignore_errors=True)
        raise ProjectError(
            f"Chalk couldn't create '{name}' in {parent_dir}. Check that you can save files in that folder, "
            "that the name has no characters like : or ?, and, if it's in OneDrive, that OneDrive is "
            "running. Then try again."
        ) from exc
    return paths


def _write_new_project(paths: ProjectPaths, name: str, resources_dir: Path) -> None:
    for directory in (paths.source_dir, paths.prompts_dir, paths.calendars_json.parent):
        directory.mkdir(parents=True, exist_ok=True)
    for subdir in OUTPUT_SUBDIRS:
        (paths.outputs_dir / subdir).mkdir(parents=True, exist_ok=True)

    shutil.copyfile(resources_dir / "config.json", paths.config_json)
    shutil.copyfile(resources_dir / "data" / "calendars.json", paths.calendars_json)
    for prompt in sorted((resources_dir / "prompts").glob("*.txt")):
        shutil.copyfile(prompt, paths.prompts_dir / prompt.name)

    (paths.root / ".gitignore").write_text(_PROJECT_GITIGNORE, encoding="utf-8")
    paths.readme.write_text(_project_readme(name), encoding="utf-8")


def open_project(root) -> ProjectPaths:
    """Return ProjectPaths for an existing project, or raise ProjectError
    if `root` doesn't look like one (no config.json)."""
    paths = ProjectPaths(Path(root))
    if not paths.config_json.is_file():
        raise ProjectError(
            f"'{paths.root}' isn't a {branding.PROJECT_NAME} course project (no config.json). "
            "Create one with `python toolkit.py init --name <course>`, or point at an existing project folder."
        )
    move_markdown_drafts(paths)
    return paths


def move_markdown_drafts(paths: ProjectPaths) -> list[Path]:
    """Move drafts saved as Markdown into outputs/ by earlier versions into
    drafts/, with their archived versions (Dec 9 UAT: the .md sat in the
    course folder while the Word copy went to Downloads). Slides stay in
    outputs/ too, since Markdown is what a slide deck is made from. A file
    already in drafts/, or one another program holds, is left where it is.
    Returns the new paths."""
    moved: list[Path] = []
    for subdir in OUTPUT_SUBDIRS:
        for folder in (paths.outputs_dir / subdir, paths.outputs_dir / subdir / ".archive"):
            if not folder.is_dir():
                continue
            destination_dir = paths.drafts_dir / folder.relative_to(paths.outputs_dir)
            for source in sorted(folder.glob("*.md")):
                destination = destination_dir / source.name
                if destination.exists():
                    continue
                keep = subdir == "slides" and folder.name != ".archive"
                try:
                    destination_dir.mkdir(parents=True, exist_ok=True)
                    (shutil.copy2 if keep else shutil.move)(str(source), str(destination))
                except OSError:
                    continue
                moved.append(destination)
    return moved


def list_projects(parent_dir) -> list[ProjectPaths]:
    """The course projects directly inside `parent_dir`, most recently
    used first (by their latest course.json, eval log, or config.json
    change), for the launch screen. Empty if the folder doesn't exist."""
    parent = Path(parent_dir)
    if not parent.is_dir():
        return []
    try:
        projects = [ProjectPaths(child) for child in parent.iterdir() if is_project(child)]
    except OSError:
        return []
    return sorted(projects, key=_last_used, reverse=True)


def is_project(folder: Path) -> bool:
    """Whether `folder` is a course project this computer can see."""
    try:
        return (folder / "config.json").is_file()
    except OSError:
        return False


def _last_used(paths: ProjectPaths) -> float:
    files = (paths.course_json, paths.eval_log, paths.config_json)
    times = []
    for path in files:
        try:
            times.append(path.stat().st_mtime)
        except OSError:  # not there, or OneDrive is moving it
            continue
    return max(times, default=0.0)


# ---- course.json -----------------------------------------------------------


def load_course(paths: ProjectPaths) -> CourseData | None:
    """Load course.json, or None if nothing has been extracted yet."""
    if not paths.course_json.exists():
        return None
    return CourseData.model_validate_json(read_text(paths.course_json))


def require_course(paths: ProjectPaths) -> CourseData:
    """The saved course, or a ProjectError saying to extract a syllabus."""
    course_data = load_course(paths)
    if course_data is None:
        raise ProjectError("Upload and extract a syllabus first — this project has no course.json yet.")
    return course_data


def save_course(paths: ProjectPaths, course_data: CourseData) -> Path:
    """Write course.json, archiving the previous version first (DECISIONS:
    course.json re-saves are archived just like outputs/)."""
    return replace_file(paths.course_json, course_json_text(course_data), eval_log_path=paths.eval_log)


def course_json_text(course_data: CourseData) -> str:
    return course_data.model_dump_json(indent=2) + "\n"


def conflict_copies(paths: ProjectPaths) -> list[Path]:
    """Other versions of course.json that OneDrive or Dropbox left beside
    it ("course-OFFICE-PC.json", "course (1).json") when two computers
    saved the course at once. Chalk reads only course.json, so the
    instructor has to say which one to keep."""
    return sorted(path for path in paths.root.glob("course*.json") if re.match(r"course[ (-]", path.name))


# ---- add -------------------------------------------------------------------


def add_source(paths: ProjectPaths, file_path, *, now: dt.datetime | None = None) -> Path:
    """Copy a source-material file into source/ and index it (PRD `add`).

    Re-adding a file with the same name archives the old copy. If
    course.json exists, its source_materials list is updated too.
    """
    file_path = Path(file_path)
    if file_path.suffix.lower() == OLD_POWERPOINT_SUFFIX:
        raise ProjectError(
            f"'{file_path.name}' is an older PowerPoint file, which Chalk can't read. Open it in "
            "PowerPoint, choose File → Save As → PowerPoint Presentation (.pptx), and add that file."
        )
    if file_path.suffix.lower() not in SOURCE_SUFFIXES:
        raise ProjectError(
            f"'{file_path.name}' can't be added. Supported source files: "
            + ", ".join(SOURCE_SUFFIXES)
            + "."
        )
    if not file_path.is_file():
        raise ProjectError(f"Couldn't find '{file_path}'. Check the path and try again.")

    destination = copy_into_source(paths, file_path)

    course_data = load_course(paths)
    if course_data is not None:
        ref = SourceMaterialRef(filename=destination.name, added_at=now or dt.datetime.now(dt.UTC))
        kept = [m for m in course_data.source_materials if m.filename != destination.name]
        save_course(paths, course_data.model_copy(update={"source_materials": [*kept, ref]}))

    metrics.append_event(
        paths.eval_log,
        "source_indexed",
        {"filename": destination.name, "source_count": len(list_source_files(paths))},
    )
    return destination


def copy_into_source(paths: ProjectPaths, file_path: Path, *, folder: Path | None = None) -> Path:
    """Copy `file_path` into source/, or `folder` (archiving a same-named
    older copy). A file already there is left where it is."""
    folder = folder or paths.source_dir
    destination = folder / file_path.name
    if file_path.resolve() == destination.resolve():
        return destination
    ensure_readable(file_path)
    return replace_file(destination, file_path.read_bytes(), eval_log_path=paths.eval_log)


def list_source_files(paths: ProjectPaths) -> list[str]:
    if not paths.source_dir.exists():
        return []
    return sorted(p.name for p in paths.source_dir.iterdir() if p.is_file())


# ---- status ----------------------------------------------------------------


def project_status(paths: ProjectPaths) -> ProjectStatus:
    """Summarize project state for `toolkit.py status` and the UI footer."""
    summary = metrics.summarize_events(metrics.read_events(paths.eval_log))
    return ProjectStatus(
        name=paths.root.name,
        course=load_course(paths),
        source_files=list_source_files(paths),
        output_counts=_count_outputs(paths),
        total_cost_usd=summary.total_cost_usd,
        rollover_count=len(summary.rollovers),
        extraction_error_count=len(summary.extraction_errors),
        consistency_failures=summary.consistency_failures,
    )


def list_output_files(paths: ProjectPaths) -> list[Path]:
    """Every current file under outputs/ (archived versions excluded),
    for the Export tab's download list."""
    if not paths.outputs_dir.exists():
        return []
    return sorted(
        p
        for p in paths.outputs_dir.rglob("*")
        if p.is_file() and ".archive" not in p.relative_to(paths.outputs_dir).parts
    )


NOT_INCLUDED_NOTE = "NOT-INCLUDED.txt"


def zip_outputs(paths: ProjectPaths) -> bytes:
    """All current outputs as one zip, paths relative to outputs/.

    A file another program holds (open in Word, or mid-sync in OneDrive)
    can't be read on Windows. It's left out and named in a note inside the
    zip, rather than failing the whole download (Dec 9 UAT)."""
    buffer = io.BytesIO()
    skipped: list[str] = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in list_output_files(paths):
            name = path.relative_to(paths.outputs_dir).as_posix()
            try:
                archive.write(path, name)
            except OSError:
                skipped.append(name)
        if skipped:
            archive.writestr(
                NOT_INCLUDED_NOTE,
                "These files were open in another program (or still syncing to OneDrive), so they "
                "aren't in this zip. Close them and download again to include them:\n"
                + "".join(f"- {name}\n" for name in skipped),
            )
    return buffer.getvalue()


def _count_outputs(paths: ProjectPaths) -> dict[str, int]:
    counts = {"top-level": 0, **{subdir: 0 for subdir in OUTPUT_SUBDIRS}}
    if not paths.outputs_dir.exists():
        return counts
    for entry in paths.outputs_dir.iterdir():
        if entry.is_file():
            counts["top-level"] += 1
        elif entry.name in OUTPUT_SUBDIRS:
            counts[entry.name] = sum(1 for p in entry.iterdir() if p.is_file())
    return counts


def _project_readme(name: str) -> str:
    return (
        f"# {name}\n\n"
        f"A {branding.PROJECT_NAME} course project.\n\n"
        "- `course.json` — the structured course; every output is built from it\n"
        "- `source/` — your syllabus and any source materials you've added\n"
        "- `outputs/` — updated syllabus, Canvas HTML, course brief, and the course materials you "
        "saved (previous versions are kept in each folder's `.archive/`)\n"
        "- `drafts/` — Chalk's working copy of each generated draft, as Markdown\n"
        "- `prompts/` — editable prompt templates\n"
        "- `data/calendars.json` — academic calendar data\n"
        "- `eval-log.json` — local metrics log (never leaves this machine)\n"
        "- `.env` — your LLM provider credentials (never commit this file)\n"
    )
