"""Small rendering helpers shared by every view."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from chalk.generation.document_export import EXPORT_FORMATS, can_export
from chalk.generation.library import DEFAULT_FORMAT
from chalk.locations import open_file
from chalk.project import ProjectPaths
from ui import session

FERPA_NOTICE = (
    "Course materials only — don't upload student work, grades, rosters, or any other "
    "student information (FERPA)."
)
KICKER = "Syllabus & course materials toolkit"
NEEDS_COURSE_MESSAGE = (
    "Start by uploading your syllabus. Chalk reads its schedule and course details, and this "
    "tab works from them."
)

def render_header(title: str) -> None:
    """Page heading: a short Utah Red kicker line over a serif title, as on
    the reference design. The kicker names what the tool is, not an
    institution, so it never reads as an official University product."""
    st.markdown(f":red[**{KICKER}**]")
    st.title(title)


def render_needs_course(tab: str) -> None:
    """What a tab shows before any syllabus is saved: why it's empty and
    a button to the Upload tab (UAT of PR #18: the old message named
    course.json, which means nothing to a professor)."""
    st.info(NEEDS_COURSE_MESSAGE, icon="📄")
    st.button("Go to Upload", key=f"needs-course-{tab}", on_click=session.go_to_tab, args=("Upload",))


def relative(path: Path, paths: ProjectPaths) -> str:
    """`path` as shown to the instructor: relative to the project folder."""
    return path.relative_to(paths.root).as_posix()


def open_button(path: Path, paths: ProjectPaths, *, key_prefix: str, label: str | None = None) -> None:
    """A button that opens one of the course folder's files in its usual
    program (Word, a PDF reader), where it is. Instructors edit that copy
    rather than a second one in Downloads (Dec 9 UAT), and Chalk never
    has to read a file Word or OneDrive is holding just to draw the page."""
    project_path = relative(path, paths)
    clicked = st.button(
        label or f"Open {project_path}", key=f"{key_prefix}-open-{project_path}", icon=":material/open_in_new:"
    )
    if clicked and not open_file(path):
        st.info(f"Open this file in File Explorer or Finder: `{path}`")


def file_type_choice(content_type: str, *, key: str) -> str:
    """The file type to save a generated document as: Word by default.
    Slides are always Markdown, so they get no choice."""
    if not can_export(content_type):
        return DEFAULT_FORMAT
    return st.selectbox("File type", EXPORT_FORMATS, key=f"{key}-format")


def saved_message(saved: Path, paths: ProjectPaths) -> str:
    return f"Saved {relative(saved, paths)} in this course's folder. Open it from the Drafts or Export tab."


# Where each Build tab sits in the usual path through Chalk, shown at the
# top of the tab (Nov 9 UAT: "direct them" so the workflow is obvious).
WORKFLOW_STEPS = {
    "Upload": "**Step 1 of 4 · Upload.** Choose your current syllabus. Chalk reads its schedule and course details.",
    "Review": "**Step 2 of 4 · Review.** Check what Chalk read, fix anything blank or wrong, then click Confirm and save.",
    "Rollover": "**Step 3 of 4 · Rollover.** Pick the new term, preview every date change, then confirm.",
    "Export": "**Step 4 of 4 · Export.** Open the new syllabus and copy the Canvas page.",
    "Generate": "**Optional · Generate.** Draft quizzes, assignments, and more from your own source materials.",
    "Drafts": "**Optional · Drafts.** Everything you saved from Generate.",
}


def render_step(tab: str) -> None:
    """The tab's place in the workflow, as a one-line caption."""
    if tab in WORKFLOW_STEPS:
        st.caption(WORKFLOW_STEPS[tab])
