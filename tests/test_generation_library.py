"""Tests for chalk.generation.library: finding saved drafts for the
Drafts tab, in content-type then week order, with their archived
versions counted."""

import datetime as dt
import os

from chalk.generation.library import delete_draft, list_saved_drafts
from chalk.metrics import read_events


def _write(path, text="draft"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_empty_project_has_no_saved_drafts(tmp_project):
    assert list_saved_drafts(tmp_project) == []


def test_drafts_are_listed_by_type_then_week(tmp_project):
    out = tmp_project.drafts_dir
    _write(out / "discussions" / "week-2-discussion.md")
    _write(out / "quizzes" / "week-10-quiz.md")
    _write(out / "quizzes" / "week-3-quiz.md")
    _write(out / "rubrics" / "lab-3-rubric.md")

    drafts = list_saved_drafts(tmp_project)

    assert [(d.spec.key, d.week_number, d.path.name) for d in drafts] == [
        ("quiz", 3, "week-3-quiz.md"),
        ("quiz", 10, "week-10-quiz.md"),
        ("discussion", 2, "week-2-discussion.md"),
        ("rubric", None, "lab-3-rubric.md"),
    ]


def test_titles_name_the_week_or_the_assignment(tmp_project):
    out = tmp_project.drafts_dir
    _write(out / "summaries" / "week-4-summary.md")
    _write(out / "assignments" / "network-design-assignment.md")

    titles = {d.path.name: d.title for d in list_saved_drafts(tmp_project)}

    assert titles == {
        "week-4-summary.md": "Week 4 — Module summary",
        "network-design-assignment.md": "Network design — Assignment creator / enhancer",
    }


def test_archived_versions_are_counted_not_listed(tmp_project):
    quizzes = tmp_project.drafts_dir / "quizzes"
    _write(quizzes / "week-3-quiz.md")
    _write(quizzes / ".archive" / "week-3-quiz-20261001-101500.md")
    _write(quizzes / ".archive" / "week-3-quiz-20261002-090000.md")
    _write(quizzes / ".archive" / "week-13-quiz-20261002-090000.md")

    (draft,) = list_saved_drafts(tmp_project)

    assert draft.path.name == "week-3-quiz.md"
    assert draft.archived_versions == 2


def test_other_files_in_output_folders_are_ignored(tmp_project):
    out = tmp_project.drafts_dir
    _write(out / "quizzes" / "notes.txt")
    _write(out / "quizzes" / "my-own-quiz.md")
    _write(out / "canvas.html")

    assert list_saved_drafts(tmp_project) == []


def test_saved_at_is_the_file_time(tmp_project):
    path = _write(tmp_project.drafts_dir / "slides" / "week-1-slides.md")
    saved = dt.datetime(2026, 10, 9, 20, 30, tzinfo=dt.UTC)
    os.utime(path, (saved.timestamp(), saved.timestamp()))

    (draft,) = list_saved_drafts(tmp_project)

    assert draft.saved_at == saved
    assert draft.saved_at.tzinfo is not None  # local time, for display


def test_deleting_a_draft_moves_it_to_the_archive(tmp_project):
    path = _write(tmp_project.drafts_dir / "quizzes" / "week-3-quiz.md", "the quiz")
    (draft,) = list_saved_drafts(tmp_project)

    archived = delete_draft(tmp_project, draft)

    assert not path.exists()
    assert archived.parent == path.parent / ".archive"
    assert archived.read_text(encoding="utf-8") == "the quiz"
    assert list_saved_drafts(tmp_project) == []
    assert [e["event_type"] for e in read_events(tmp_project.eval_log)][-1] == "archive"


def test_copies_saved_for_the_instructor_are_listed_with_the_draft(tmp_project):
    _write(tmp_project.drafts_dir / "quizzes" / "week-3-quiz.md")
    word = _write(tmp_project.outputs_dir / "quizzes" / "week-3-quiz.docx")
    pdf = _write(tmp_project.outputs_dir / "quizzes" / "week-3-quiz.pdf")
    _write(tmp_project.outputs_dir / "quizzes" / "week-4-quiz.docx")  # another week's

    (draft,) = list_saved_drafts(tmp_project)

    assert draft.copies == (word, pdf)


def test_save_document_writes_the_chosen_format_into_outputs(tmp_project):
    from chalk.generation.library import save_document
    from chalk.generation.specs import SPECS

    first = save_document(tmp_project, SPECS["quiz"], stem="week-3-quiz", text="## Q1", subject="Week 3")
    again = save_document(tmp_project, SPECS["quiz"], stem="week-3-quiz", text="## Q2", subject="Week 3")

    assert first == again == tmp_project.outputs_dir / "quizzes" / "week-3-quiz.docx"
    assert len(list((first.parent / ".archive").iterdir())) == 1


def test_markdown_drafts_from_earlier_versions_move_out_of_outputs(tmp_project):
    # Dec 9 UAT: the .md sat in the course folder, the Word copy in Downloads.
    from chalk.project import move_markdown_drafts, open_project

    quizzes = tmp_project.outputs_dir / "quizzes"
    _write(quizzes / "week-3-quiz.md", "quiz")
    _write(quizzes / ".archive" / "week-3-quiz-20261001-101500.md", "old quiz")
    _write(tmp_project.outputs_dir / "slides" / "week-1-slides.md", "slides")
    _write(tmp_project.outputs_dir / "course-brief.md", "brief")  # not a draft

    open_project(tmp_project.root)

    (quiz, slides) = list_saved_drafts(tmp_project)
    assert quiz.path == tmp_project.drafts_dir / "quizzes" / "week-3-quiz.md"
    assert quiz.archived_versions == 1
    assert not list(quizzes.rglob("*.md"))
    assert slides.path.read_text(encoding="utf-8") == "slides"
    assert (tmp_project.outputs_dir / "slides" / "week-1-slides.md").exists()  # a deck is made from it
    assert (tmp_project.outputs_dir / "course-brief.md").exists()
    assert move_markdown_drafts(tmp_project) == []  # nothing left to move
