"""Saved drafts (the Drafts tab): Chalk's Markdown working copies under
drafts/, found by the names `engine.output_path_for` gives them, with each
one's archived earlier versions counted and the copies saved for the
instructor (Word, PDF, or Markdown, under outputs/) listed. Deleting a
draft archives it too, so nothing is lost.

Only files named the way Chalk saves them are listed (`week-3-quiz.md`,
`lab-3-rubric.md`), so an instructor's own files in those folders aren't
mistaken for drafts.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

from chalk.archiving import archive_before_write, replace_files
from chalk.generation.document_export import (
    EXPORT_FORMATS,
    can_export,
    document_title,
    export_document,
)
from chalk.generation.specs import SPECS, ContentSpec
from chalk.project import ProjectPaths

_ARCHIVE_SUFFIX = r"-\d{8}-\d{6}"
DEFAULT_FORMAT = EXPORT_FORMATS[0]  # Word: what instructors edit and post (Nov 2026 UAT)
_COPY_SUFFIXES = (".docx", ".pdf", ".md")


@dataclass(frozen=True)
class SavedDraft:
    """A draft saved under outputs/, as the Drafts tab lists it."""
    spec: ContentSpec
    path: Path
    week_number: int | None
    name: str
    saved_at: dt.datetime
    archived_versions: int
    copies: tuple[Path, ...] = ()

    @property
    def subject(self) -> str:
        if self.week_number is not None:
            return f"Week {self.week_number}"
        return self.name.replace("-", " ").capitalize()  # the file name's slug, e.g. "Lab 3"

    @property
    def title(self) -> str:
        return f"{self.subject} — {self.spec.label}"


def list_saved_drafts(paths: ProjectPaths) -> list[SavedDraft]:
    """Every saved draft, in content-type order (as on the Generate tab),
    then by week number or name."""
    drafts: list[SavedDraft] = []
    for spec in SPECS.values():
        folder = paths.drafts_dir / spec.output_subdir
        if not folder.is_dir():
            continue
        found = [d for p in folder.glob("*.md") if (d := _draft_for(paths, spec, p)) is not None]
        drafts += sorted(found, key=lambda d: (d.week_number or 0, d.name))
    return drafts


def save_document(
    paths: ProjectPaths, spec: ContentSpec, *, stem: str, text: str, subject: str, file_format: str = DEFAULT_FORMAT,
    working_copy: Path | None = None,
) -> Path:
    """Write a draft for the instructor into outputs/<type>/ in
    `file_format`, archiving the previous copy (Dec 9 UAT: saved where the
    course's other files are, not the browser's Downloads folder). Slides
    are always Markdown: that's what a deck is built from. `working_copy`,
    for a new draft, is the Markdown file to write `text` to as well; both
    are saved or neither is."""
    if can_export(spec.key):
        data, extension, _ = export_document(
            text, file_format, content_type=spec.key, title=document_title(spec.key, subject)
        )
    else:
        data, extension = text.encode("utf-8"), "md"
    path = paths.outputs_dir / spec.output_subdir / f"{stem}.{extension}"
    working = {working_copy: text} if working_copy is not None else {}
    replace_files({**working, path: data}, eval_log_path=paths.eval_log)
    return path


def delete_draft(paths: ProjectPaths, draft: SavedDraft) -> Path | None:
    """Move a draft into its folder's .archive/ (logged like any archive).
    Copies saved in outputs/ are the instructor's files now, so they stay.
    Returns the archived path, or None if the file was already gone."""
    return archive_before_write(draft.path, eval_log_path=paths.eval_log)


def _draft_for(paths: ProjectPaths, spec: ContentSpec, path: Path) -> SavedDraft | None:
    if spec.per_week:
        match = re.fullmatch(rf"week-(\d+)-{re.escape(spec.key)}", path.stem)
        if match is None:
            return None
        week_number, name = int(match.group(1)), path.stem
    else:
        match = re.fullmatch(rf"(.+)-{re.escape(spec.key)}", path.stem)
        if match is None:
            return None
        week_number, name = None, match.group(1)
    return SavedDraft(
        spec=spec,
        path=path,
        week_number=week_number,
        name=name,
        saved_at=dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC).astimezone(),
        archived_versions=_count_archived(path),
        copies=tuple(
            copy
            for suffix in _COPY_SUFFIXES
            if (copy := paths.outputs_dir / spec.output_subdir / f"{path.stem}{suffix}").is_file()
        ),
    )


def _count_archived(path: Path) -> int:
    archive = path.parent / ".archive"
    if not archive.is_dir():
        return 0
    pattern = re.compile(re.escape(path.stem) + _ARCHIVE_SUFFIX + re.escape(path.suffix))
    return sum(1 for p in archive.iterdir() if pattern.fullmatch(p.name))
