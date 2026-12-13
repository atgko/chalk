"""Archive-before-overwrite (F-06, extended by DECISIONS.md to cover
course.json in addition to outputs/*).

Before any file write that would overwrite an existing file, the existing
version is kept in a sibling `.archive/` directory with a timestamp
suffix. This is the one shared mechanism every output-writing feature
(rollover, generation, course.json re-save) calls into, rather than each
one growing its own archiving code path (PLAN.md Risk #5).

Writes are all-or-nothing (`replace_files`), because course folders are
often in OneDrive, which can hold any file at any moment: the new version
is written beside the old one and swapped in only when it's complete, so
a file never goes missing partway, and files that belong together (a
rollover's) all change or none do.
"""

from __future__ import annotations

import datetime as dt
import logging
import os
import shutil
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from chalk import metrics
from chalk.errors import FileAccessError, FileInUseError
from chalk.file_access import retrying

logger = logging.getLogger(__name__)


@dataclass
class _Replacement:
    path: Path
    draft: Path  # the new version, complete, in the same folder
    archived: Path | None = None  # the old version's copy, if there was one
    swapped: bool = False


def replace_file(
    path: Path, content: str | bytes, *, eval_log_path: Path | None = None, now: dt.datetime | None = None
) -> Path:
    """Write `content` to `path`, archiving any previous version."""
    replace_files({path: content}, eval_log_path=eval_log_path, now=now)
    return path


def replace_file_unarchived(path: Path, content: str) -> None:
    """Write one of Chalk's own settings files, keeping no old version."""
    draft = path.parent / f".chalk-{uuid.uuid4().hex}.tmp"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text(content, encoding="utf-8")
        retrying(lambda: os.replace(draft, path))
    except OSError as exc:
        raise FileAccessError(path) from exc
    finally:
        _remove(draft)


def replace_files(
    contents: Mapping[Path, str | bytes], *, eval_log_path: Path | None = None, now: dt.datetime | None = None
) -> None:
    """Write every file in `contents`, archiving any previous versions, or
    change none of them. Raises FileInUseError naming a file another
    program holds, or FileAccessError for one that can't be written for
    another reason. Text is written as UTF-8."""
    replacements: list[_Replacement] = []
    current = None
    try:
        for current, content in contents.items():
            current.parent.mkdir(parents=True, exist_ok=True)
            # OneDrive doesn't sync .tmp files.
            replacement = _Replacement(current, current.parent / f".chalk-{uuid.uuid4().hex}.tmp")
            replacements.append(replacement)
            replacement.draft.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        for replacement in replacements:
            current = replacement.path
            if current.exists():
                archived = _archive_path(current, now)
                replacement.archived = archived
                retrying(lambda source=current, target=archived: shutil.copy2(source, target))
        for replacement in replacements:
            current = replacement.path
            retrying(lambda item=replacement: os.replace(item.draft, item.path))
            replacement.swapped = True
    except OSError as exc:
        _undo(replacements)
        error = FileInUseError if isinstance(exc, PermissionError) else FileAccessError
        raise error(current) from exc
    finally:
        for replacement in replacements:
            _remove(replacement.draft)

    for replacement in replacements:
        if replacement.archived is not None:
            _log_archive(eval_log_path, replacement.path, replacement.archived)


def archive_before_write(
    path: Path, *, eval_log_path: Path | None = None, now: dt.datetime | None = None
) -> Path | None:
    """If `path` exists, move it into `path.parent/.archive/` with a
    timestamp suffix: how a file is deleted. To replace one, use
    `replace_file`, which never leaves `path` missing.

    Returns the archived file's new path, or None if there was nothing to
    archive (not an error). If `eval_log_path` is given and a file was
    actually archived, logs an `archive` event (PRD section 6.7).
    """
    if not path.exists():
        return None
    try:
        archived_path = _archive_path(path, now)
        retrying(lambda: shutil.move(str(path), str(archived_path)))
    except PermissionError:
        raise FileInUseError(path) from None
    except OSError as exc:
        raise FileAccessError(path) from exc
    _log_archive(eval_log_path, path, archived_path)
    return archived_path


def _archive_path(path: Path, now: dt.datetime | None) -> Path:
    """A free name in .archive/. Two versions archived in the same second
    get timestamps a second apart, so neither replaces the other."""
    archive_dir = path.parent / ".archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    when = now or dt.datetime.now()
    while True:
        candidate = archive_dir / f"{path.stem}-{when.strftime('%Y%m%d-%H%M%S')}{path.suffix}"
        if not candidate.exists():
            return candidate
        when += dt.timedelta(seconds=1)


def _undo(replacements: list[_Replacement]) -> None:
    """Put back every file already swapped. An archived copy is removed
    only once its original is known to be in place."""
    for replacement in replacements:
        try:
            if replacement.swapped and replacement.archived is None:
                retrying(replacement.path.unlink)
            elif replacement.swapped:
                shutil.copy2(replacement.archived, replacement.draft)
                retrying(lambda item=replacement: os.replace(item.draft, item.path))
        except OSError:
            logger.exception("Couldn't put back %s; its old version is %s", replacement.path, replacement.archived)
            continue
        if replacement.archived is not None:
            _remove(replacement.archived)


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Couldn't remove %s", path)


def _log_archive(eval_log_path: Path | None, path: Path, archived_path: Path) -> None:
    if eval_log_path is not None:
        metrics.append_event(
            eval_log_path, "archive", {"original_path": str(path), "archived_path": str(archived_path)}
        )
