"""A minimal PowerPoint (.pptx) file for tests: just the parts Chalk
reads (the slide order, each slide's text, and speaker notes), without
python-pptx. Slides are stored out of display order on purpose, as they
are after an instructor reorders a deck."""

from __future__ import annotations

import zipfile
from pathlib import Path

_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
_SLIDE = f"{_R}/slide"
_NOTES = f"{_R}/notesSlide"


def build_deck(path: Path, slides: list[tuple[list[str], str]]) -> Path:
    """`slides` in display order: (each paragraph's text, speaker notes or "").
    Slide N in display order is stored as slide{len - N + 1}.xml."""
    count = len(slides)
    with zipfile.ZipFile(path, "w") as deck:
        ids, rels = [], []
        for position, (paragraphs, notes) in enumerate(slides):
            number = count - position
            ids.append(f'<p:sldId id="{256 + position}" r:id="rId{number}"/>')
            rels.append(f'<Relationship Id="rId{number}" Type="{_SLIDE}" Target="slides/slide{number}.xml"/>')
            deck.writestr(f"ppt/slides/slide{number}.xml", _shape_xml("sld", paragraphs))
            if notes:
                deck.writestr(f"ppt/notesSlides/notesSlide{number}.xml", _shape_xml("notes", [notes]))
                deck.writestr(
                    f"ppt/slides/_rels/slide{number}.xml.rels",
                    f'<Relationships xmlns="{_PKG}"><Relationship Id="rId9" Type="{_NOTES}" '
                    f'Target="../notesSlides/notesSlide{number}.xml"/></Relationships>',
                )
        deck.writestr(
            "ppt/presentation.xml",
            f'<p:presentation xmlns:p="{_P}" xmlns:r="{_R}"><p:sldIdLst>{"".join(ids)}</p:sldIdLst></p:presentation>',
        )
        deck.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="{_PKG}">{"".join(rels)}</Relationships>')
    return path


def _shape_xml(root: str, paragraphs: list[str]) -> str:
    body = "".join(f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>" for text in paragraphs)
    return f'<p:{root} xmlns:p="{_P}" xmlns:a="{_A}"><p:cSld><p:spTree><p:sp><p:txBody>{body}</p:txBody></p:sp></p:spTree></p:cSld></p:{root}>'
