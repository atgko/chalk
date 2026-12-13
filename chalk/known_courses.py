"""Courses kept outside the usual courses folder, so the launch screen can
list them again.

An instructor can save a course anywhere, such as a OneDrive folder for
their teaching. Chalk lists its own courses folder by looking in it; a
course elsewhere is remembered here when it's created or opened. The list
sits in the courses folder with Chalk's other per-person settings. If that
folder syncs between computers, a path that doesn't exist on this one is
skipped but kept, since it may be right on the other.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from chalk.archiving import replace_file_unarchived
from chalk.errors import ChalkError
from chalk.locations import default_projects_dir
from chalk.project import ProjectPaths, is_project

LIST_FILE_NAME = "Chalk course list.json"
_MAX_COURSES = 50

logger = logging.getLogger(__name__)


def list_path() -> Path:
    return default_projects_dir() / LIST_FILE_NAME


def remember(root: Path) -> None:
    """Put `root` first in the list. Failing to save it never stops a
    course from opening."""
    root = str(Path(root).absolute())
    known = _read()
    if known[:1] == [root]:
        return
    folders = [root, *(folder for folder in known if folder != root)][:_MAX_COURSES]
    try:
        replace_file_unarchived(list_path(), json.dumps({"courses": folders}, indent=2) + "\n")
    except ChalkError:
        logger.warning("Couldn't remember the course folder %s", root, exc_info=True)


def known_courses() -> list[ProjectPaths]:
    """The remembered courses that exist on this computer, latest first."""
    return [ProjectPaths(Path(folder)) for folder in _read() if is_project(Path(folder))]


def _read() -> list[str]:
    """The remembered folders; a missing or damaged list means none."""
    try:
        folders = json.loads(list_path().read_text(encoding="utf-8"))["courses"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [folder for folder in folders if isinstance(folder, str)] if isinstance(folders, list) else []
