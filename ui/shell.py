"""App shell: project resolution, first-run setup, the tabs (grouped as
Build, Grading Assistant, and Settings; ui/session.py), tab gating, and
the provider/cost footer (PRD section 7, DECISIONS.md).

Every tab renders inside `_guarded`, so no traceback ever reaches the
screen: ChalkErrors show their plain-English message, anything
unexpected shows a short notice and is logged to the terminal.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

import streamlit as st

from chalk import branding
from chalk.config import (
    adopt_project_provider,
    apply_provider_env,
    describe_provider,
    effective_env,
    env_is_configured,
)
from chalk.errors import ChalkError, FileAccessError
from chalk.locations import open_in_file_manager
from chalk.metrics import read_events, summarize_events
from chalk.models import CourseData
from chalk.project import ProjectPaths, conflict_copies, load_course, open_project
from ui import (
    background,
    drafts_view,
    export_view,
    generate_view,
    grading_view,
    metrics_view,
    more_settings_view,
    project_picker,
    review_view,
    rollover_view,
    session,
    settings_view,
    setup_view,
    upload_view,
    workflow_search,
)
from ui.common import render_header, render_needs_course, render_step

TAB_NAMES = tuple(tab for tabs in session.TAB_GROUPS.values() for tab in tabs)
# Tabs that work from a saved course: dimmed until there is one. Metrics isn't one:
# it reads only the cost log, and an AI PDF read is charged before any course is saved.
NEEDS_COURSE_TABS = ("Rollover", "Generate", "Export")

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> None:
    st.set_page_config(page_title=branding.PROJECT_NAME, page_icon="📘", layout="wide")

    paths = _resolve_project(sys.argv[1:] if argv is None else argv)
    if paths is None:
        project_picker.render()
        return

    try:
        adopt_project_provider(paths.env)
        apply_provider_env(paths.env)
        needs_setup = not env_is_configured(paths.env) and not session.setup_skipped()
    except FileAccessError as exc:
        render_header(branding.PROJECT_NAME)
        _render_course_line(paths)
        _render_unavailable(exc)
        return
    if needs_setup:
        _guarded(setup_view.render, paths)
        return

    render_header(branding.PROJECT_NAME)
    _render_course_line(paths)
    message = session.pop_flash()
    if message:
        st.success(message)
    background.show_toasts()

    try:
        course_data = _load_course_or_warn(paths)
    except FileAccessError as exc:
        # Not the tabs with no course: they'd say to upload the syllabus again.
        _render_unavailable(exc)
        return
    _warn_of_conflict_copies(paths)
    tab_was_requested = session.apply_tab_request()
    background.clear_mark(session.active_tab())
    with st.container(key=session.GROUP_TAB_KEY):
        build_group, grading, settings_group = st.tabs(
            tuple(session.TAB_GROUPS),
            key=session.tabs_widget_key(session.GROUP_TAB_KEY),
            on_change=session.on_group_change,
        )
    with build_group:
        upload, review, rollover, generate, drafts, export = _sub_tabs("Build")
    with settings_group:
        settings, metrics, more_settings = _sub_tabs("Settings")
    with upload:
        render_step("Upload")
        _guarded(upload_view.render, paths)
    with review:
        render_step("Review")
        _guarded(review_view.render, paths, course_data)
    for tab, name, view in (
        (rollover, "Rollover", rollover_view),
        (generate, "Generate", generate_view),
        (export, "Export", export_view),
    ):
        with tab:
            render_step(name)
            _warn_if_unsaved_extraction(course_data)
            _gated(name, course_data, view.render, paths, course_data)
    with drafts:
        render_step("Drafts")
        _guarded(drafts_view.render, paths)
    with metrics:
        _guarded(metrics_view.render, paths)
    with grading:
        _guarded(grading_view.render, paths)
    with settings:
        _guarded(settings_view.render, paths)
    with more_settings:
        _guarded(more_settings_view.render)
    background.render_tab_marks(
        session.TAB_GROUPS,
        session.GROUP_TAB_KEY,
        session.SUB_TAB_KEYS,
        inactive=NEEDS_COURSE_TABS if course_data is None else (),
    )

    _render_footer(paths)
    if tab_was_requested:
        _scroll_to_top()  # last, so it never moves the tabs (that left the old row on screen)


def _sub_tabs(group: str):
    """A group's own row of tabs."""
    row_key = session.SUB_TAB_KEYS[group]
    key = session.tabs_widget_key(row_key)
    with st.container(key=row_key):
        return st.tabs(session.TAB_GROUPS[group], key=key, on_change=session.on_sub_tab_change, args=(key,))


def _scroll_to_top() -> None:
    """Show a tab the app just opened from its top. The browser keeps the
    scroll position, so Confirm and save, at the bottom of Review, opened
    Rollover at the bottom too (Nov 11 UAT). The round in the script makes
    each one new, so it runs again on the next switch."""
    st.html(
        f"<script>/* {session.tab_round()} */"
        "document.querySelector('[data-testid=\"stMain\"]')?.scrollTo({top: 0});"
        "</script>",
        unsafe_allow_javascript=True,
    )


ALL_COURSES = "All courses"


def _render_course_line(paths: ProjectPaths) -> None:
    """A way back to the projects list, then the open course. The button
    leads the line, bordered, where people look for "back": as a plain
    text "Switch course" at the far right it went unnoticed (UAT round 2).
    Leaving waits for a running job, whose result belongs to this course.
    The "Jump to…" dropdown ends the line."""
    busy = background.any_running()
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.button(
            ALL_COURSES,
            key="switch-course",
            icon=":material/arrow_back:",
            on_click=session.leave_project,
            disabled=busy,
            help="Wait for the current AI work to finish first." if busy else "Open or create another course.",
        )
        st.caption(f"Course project: {paths.root.name}")
        workflow_search.render()


def _resolve_project(argv: list[str]) -> ProjectPaths | None:
    paths = session.get_project()
    if paths is None:
        if session.is_switching_course():
            return None
        root = project_picker.project_from_argv(argv)
        if root is None:
            return None
    else:
        root = paths.root
    try:
        paths = open_project(root)
    except ChalkError as exc:
        st.error(exc.user_message)
        return None
    session.set_project(paths)
    return paths


def _load_course_or_warn(paths: ProjectPaths) -> CourseData | None:
    try:
        return load_course(paths)
    except ValueError:
        st.error(
            "Chalk couldn't read this course's saved details (course.json) — the file may have been "
            "edited by hand. Upload the syllabus again to replace it (the old file will be archived)."
        )
        return None


def _render_unavailable(exc: FileAccessError) -> None:
    """The course is there, but its files can't be read right now."""
    st.error(exc.user_message)
    st.button("Try again", type="primary", key="retry-open-course")


def _warn_of_conflict_copies(paths: ProjectPaths) -> None:
    """Two computers saved this course before OneDrive synced them."""
    copies = conflict_copies(paths)
    if not copies:
        return
    names = ", ".join(f"`{path.name}`" for path in copies)
    st.warning(
        f"This course's folder has another copy of its saved details: {names}. That usually means it was "
        "changed on two computers before OneDrive finished syncing. Chalk is using `course.json`. If that's "
        "the version you want, delete the other copy. If not, move `course.json` out of the folder and rename "
        "the other copy to `course.json`."
    )
    if st.button("Open the course folder", key="open-conflict-folder") and not open_in_file_manager(paths.root):
        st.info(f"The course folder is `{paths.root}`.")


def _warn_if_unsaved_extraction(course_data: CourseData | None) -> None:
    """These tabs work from the saved course.json. A newly extracted
    syllabus isn't used until it's confirmed on the Review tab — say so,
    or the tab silently shows the previous course (teammate testing: a
    16-week upload showed the saved 10-week demo course's duration)."""
    pending = session.get_pending_extraction()
    if pending is None or course_data is None:
        return
    st.warning(
        f"You extracted {pending.course_data.course.title} but haven't saved it yet. This tab still "
        f"shows the saved course ({course_data.course.title}). Click **Confirm and save** on the "
        "Review tab to use the new syllabus, or **Discard** there to drop it."
    )


def _gated(tab: str, course_data: CourseData | None, render: Callable, *args) -> None:
    if course_data is None:
        render_needs_course(tab)
        return
    _guarded(render, *args)


def _guarded(render: Callable, *args) -> None:
    try:
        render(*args)
    except ChalkError as exc:
        st.error(exc.user_message)
    except Exception as exc:
        logger.exception("Unexpected error in %s", getattr(render, "__module__", render))
        st.error(
            f"Something unexpected went wrong ({type(exc).__name__}). Details were written to the "
            "terminal window running the app. Your files have not been changed."
        )


def _render_footer(paths: ProjectPaths) -> None:
    st.divider()
    try:
        cost = summarize_events(read_events(paths.eval_log)).total_cost_usd
        provider = describe_provider(effective_env(paths.env))
    except FileAccessError as exc:
        st.caption(exc.user_message)
        return
    st.caption(f"Provider: {provider} · Project cost to date: ${cost:.4f}")
