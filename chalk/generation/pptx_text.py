"""Text from a PowerPoint (.pptx) deck, as generation source material
(Dec 9 UAT: lecture slides are most of what an instructor has to draft
from). A .pptx is a zip of XML parts, so the standard library reads it:
no extra package to ship in the download.

Slides come in the order the deck shows them (presentation.xml), not the
order their files were created, and each slide's speaker notes follow
its text. A damaged file gives "", as a scanned PDF does.
"""

from __future__ import annotations

import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_NOTES_TYPE = "/notesSlide"


def read_pptx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as deck:
            slides = [_slide_text(deck, number, part) for number, part in enumerate(_slide_parts(deck), 1)]
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, OSError):
        return ""
    return "\n\n".join(slide for slide in slides if slide)


def _slide_parts(deck: zipfile.ZipFile) -> list[str]:
    """The slides' part names in display order."""
    targets = _relationships(deck, "ppt/presentation.xml")
    presentation = ElementTree.fromstring(deck.read("ppt/presentation.xml"))
    return [
        targets[slide_id.get(f"{_R}id")][0]
        for slide_id in presentation.iter(f"{_P}sldId")
        if slide_id.get(f"{_R}id") in targets
    ]


def _slide_text(deck: zipfile.ZipFile, number: int, part: str) -> str:
    lines = _paragraphs(deck.read(part))
    notes = next(
        (target for target, kind in _relationships(deck, part).values() if kind.endswith(_NOTES_TYPE)), None
    )
    if notes is not None and notes in deck.namelist():
        note_text = " ".join(line for line in _paragraphs(deck.read(notes)) if not line.isdigit())
        if note_text:
            lines.append(f"Speaker notes: {note_text}")
    return "\n".join([f"Slide {number}", *lines]) if lines else ""


def _paragraphs(xml: bytes) -> list[str]:
    root = ElementTree.fromstring(xml)
    lines = ("".join(run.text or "" for run in paragraph.iter(f"{_A}t")) for paragraph in root.iter(f"{_A}p"))
    return [line.strip() for line in lines if line.strip()]


def _relationships(deck: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """A part's relationships: id -> (target part name, type)."""
    folder, name = posixpath.split(part)
    rels_name = posixpath.join(folder, "_rels", f"{name}.rels")
    if rels_name not in deck.namelist():
        return {}
    root = ElementTree.fromstring(deck.read(rels_name))
    return {
        rel.get("Id"): (posixpath.normpath(posixpath.join(folder, rel.get("Target", ""))), rel.get("Type", ""))
        for rel in root.iter(f"{_PKG}Relationship")
    }
