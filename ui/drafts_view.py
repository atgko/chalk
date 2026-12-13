"""Drafts tab: the drafts saved from the Generate tab, by content type and
week, each with a preview, the copies saved in the course folder (opened
where they are), and a way to save it as another file type. Earlier
versions stay in each folder's .archive/ and are only counted here.
Deleting a draft (after a confirm checkbox) moves it there too."""

from __future__ import annotations

import streamlit as st

from chalk.file_access import read_text
from chalk.generation.library import SavedDraft, delete_draft, list_saved_drafts, save_document
from chalk.project import ProjectPaths
from ui import common, session

ALL_TYPES = "All types"


def render(paths: ProjectPaths) -> None:
    drafts = list_saved_drafts(paths)
    if not drafts:
        st.info("No saved drafts yet. Generate one on the Generate tab and click Save.")
        return

    labels = list(dict.fromkeys(d.spec.label for d in drafts))
    shown = st.selectbox("Show", [ALL_TYPES, *labels])
    if shown != ALL_TYPES:
        drafts = [d for d in drafts if d.spec.label == shown]
    count = f"{len(drafts)} saved draft{'s' if len(drafts) != 1 else ''}"
    st.caption(f"{count}. Saving a new version archives the old one.")

    for draft in drafts:
        with st.expander(draft.title):
            _render_draft(paths, draft)


def _render_draft(paths: ProjectPaths, draft: SavedDraft) -> None:
    st.caption(_describe(draft))
    text = read_text(draft.path)
    if draft.spec.key == "slides":
        st.code(text, language="markdown")
    else:
        st.markdown(text)

    key = f"drafts-{common.relative(draft.path, paths)}"
    for column, copy in zip(st.columns(max(len(draft.copies), 1)), draft.copies, strict=False):
        with column:
            common.open_button(copy, paths, key_prefix=key, label=f"Open {copy.name}")
    _render_save(paths, draft, text, key=key)
    _render_delete(paths, draft, key=key)


def _render_save(paths: ProjectPaths, draft: SavedDraft, text: str, *, key: str) -> None:
    """Save the draft into the course folder in another file type (Dec 9
    UAT: never to the browser's Downloads folder)."""
    file_format = common.file_type_choice(draft.spec.key, key=key)
    if st.button("Save to the course folder", key=f"{key}-save"):
        saved = save_document(
            paths, draft.spec, stem=draft.path.stem, text=text, subject=draft.subject, file_format=file_format
        )
        session.flash(common.saved_message(saved, paths))
        st.rerun()


def _render_delete(paths: ProjectPaths, draft: SavedDraft, *, key: str) -> None:
    confirmed = st.checkbox(
        "Yes — delete this draft (it moves to .archive/)", key=f"{key}-confirm-delete"
    )
    if st.button("Delete", disabled=not confirmed, key=f"{key}-delete"):
        delete_draft(paths, draft)
        st.toast(f"Deleted {draft.title}. Copies you saved in outputs/ are kept.")
        st.rerun()


def _describe(draft: SavedDraft) -> str:
    saved = f"{draft.saved_at:%b} {draft.saved_at.day}, {draft.saved_at:%Y}"
    parts = [f"Saved {saved}"]
    if draft.copies:
        parts.append(f"in outputs/{draft.spec.output_subdir}/")
    else:
        parts.append("no copy in outputs/ yet")
    if draft.archived_versions:
        count = draft.archived_versions
        parts.append(f"{count} earlier version{'s' if count != 1 else ''} kept")
    return " · ".join(parts)
