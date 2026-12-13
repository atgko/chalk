"""Reading and writing files another program may be holding.

Course folders often live in OneDrive. While it syncs a file, Windows
refuses access to it, usually for well under a second; and a file kept
online only can't be read without a connection. So Chalk tries again
briefly, then raises FileAccessError, which says what to do, instead of
showing a raw error. A file that doesn't exist is still a
FileNotFoundError: that's not OneDrive, and callers handle it themselves.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from chalk.errors import FileAccessError

T = TypeVar("T")

# Seconds between tries: about a second in all, longer than a typical sync holds a file.
RETRY_DELAYS = (0.1, 0.2, 0.3, 0.4)


def retrying(action: Callable[[], T]) -> T:
    """Run `action`, trying again while the file is held. The last
    try's OSError is raised as it is."""
    for delay in RETRY_DELAYS:
        try:
            return action()
        except FileNotFoundError:
            raise
        except OSError:
            time.sleep(delay)
    return action()


def read_text(path: Path) -> str:
    """The text of a course file, or FileAccessError if it can't be read now."""
    try:
        return retrying(lambda: path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise FileAccessError(path) from exc


def ensure_readable(path: Path) -> None:
    """Raise FileAccessError if `path` can't be read now. For files a
    library (python-docx, pypdf) is about to open by name."""

    def read_first_byte() -> None:
        with path.open("rb") as handle:
            handle.read(1)

    try:
        retrying(read_first_byte)
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise FileAccessError(path) from exc
