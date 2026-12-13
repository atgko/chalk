"""Course folders in OneDrive: a file that's held, unavailable, or edited
on two computers. Windows' refusals are simulated, so these run anywhere."""

import json
import os
from pathlib import Path

import pytest

from chalk import archiving, file_access, known_courses, metrics
from chalk.archiving import replace_file, replace_files
from chalk.errors import FileAccessError, FileInUseError, ProjectError
from chalk.pipeline import confirm_rollover, preview_rollover, save_reviewed_course
from chalk.project import conflict_copies, init_project, load_course, open_project
from tests.test_app import assert_no_exception, click, launch, texts
from ui import project_picker, session

pytestmark = pytest.mark.usefixtures("isolated_env")
LOCKED = PermissionError(13, "Permission denied")
OFFLINE = OSError(22, "Invalid argument")  # an online-only file with no connection


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(file_access, "RETRY_DELAYS", (0, 0))


def hold(monkeypatch, name: str, error: OSError = LOCKED, *, times: int | None = None) -> None:
    """Refuse to replace the file called `name`, `times` times (None: always)."""
    real, left = os.replace, [times]

    def replace(source, target):
        if Path(target).name == name and left[0] != 0:
            if left[0] is not None:
                left[0] -= 1
            raise error
        return real(source, target)

    monkeypatch.setattr(archiving.os, "replace", replace)


def unreadable(monkeypatch, name: str, error: OSError) -> None:
    real_open, real_read = Path.open, Path.read_text

    def refuse(real):
        def wrapped(self, *args, **kwargs):
            if self.name == name:
                raise error
            return real(self, *args, **kwargs)

        return wrapped

    monkeypatch.setattr(Path, "open", refuse(real_open))
    monkeypatch.setattr(Path, "read_text", refuse(real_read))


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and p.name != "eval-log.json"
    }


# ---- Saving: all or nothing -----------------------------------------------------


def test_a_held_file_keeps_its_old_version_and_leaves_nothing_behind(tmp_path, monkeypatch):
    path = replace_file(tmp_path / "course.json", "old")
    hold(monkeypatch, "course.json")

    with pytest.raises(FileInUseError):
        replace_file(path, "new")

    assert snapshot(tmp_path) == {"course.json": b"old"}


def test_a_file_held_for_a_moment_is_tried_again(tmp_path, monkeypatch):
    path = replace_file(tmp_path / "course.json", "old")
    hold(monkeypatch, "course.json", times=2)

    replace_file(path, "new")

    assert path.read_text() == "new"
    assert [p.read_text() for p in (tmp_path / ".archive").iterdir()] == ["old"]


def test_files_that_belong_together_are_all_put_back(tmp_path, monkeypatch):
    first, new, last = tmp_path / "a.md", tmp_path / "b.md", tmp_path / "c.md"
    replace_files({first: "old a", last: "old c"})
    hold(monkeypatch, "c.md", OFFLINE)

    with pytest.raises(FileAccessError):
        replace_files({first: "new a", new: "new b", last: "new c"})

    assert snapshot(tmp_path) == {"a.md": b"old a", "c.md": b"old c"}


def test_two_saves_in_one_second_keep_both_old_versions(tmp_path):
    path = tmp_path / "course.json"
    for text in ("one", "two", "three"):
        replace_file(path, text)

    assert sorted(p.read_text() for p in (tmp_path / ".archive").iterdir()) == ["one", "two"]


def test_a_held_log_never_loses_the_course(sourced_course, monkeypatch):
    paths, course = sourced_course
    unreadable(monkeypatch, "eval-log.json", LOCKED)

    save_reviewed_course(paths, course)

    assert load_course(paths) == course


@pytest.mark.parametrize("held", ["canvas.html", "course.json"])
def test_a_rollover_stopped_by_a_held_file_changes_nothing(sourced_course, monkeypatch, held):
    paths, course = sourced_course
    confirm_rollover(paths, preview_rollover(paths, course, "Spring 2027", llm_generate_topics=False))
    plan = preview_rollover(paths, load_course(paths), "Fall 2027", llm_generate_topics=False)
    before = snapshot(paths.root)

    with monkeypatch.context() as patch:
        hold(patch, held)
        with pytest.raises(FileInUseError):
            confirm_rollover(paths, plan)
    assert snapshot(paths.root) == before

    confirm_rollover(paths, plan)
    assert load_course(paths).course.term == "Fall 2027"
    assert "Fall 2027" in paths.canvas_html.read_text(encoding="utf-8")


# ---- Opening and creating -------------------------------------------------------


@pytest.fixture
def sourced_course(tmp_project, tmp_path):
    from chalk.pipeline import extract_syllabus
    from tests.fixtures import md_builder

    course, _ = extract_syllabus(tmp_project, md_builder.build_minimal_syllabus(tmp_path / "s.md"))
    save_reviewed_course(tmp_project, course)
    return tmp_project, load_course(tmp_project)


def launch_past_setup(paths):
    return launch(paths, **{session._SETUP_SKIPPED_KEY: True})


@pytest.mark.parametrize("error", [LOCKED, OFFLINE], ids=["locked", "offline"])
def test_a_course_that_cant_be_read_says_so_and_can_be_retried(sourced_course, monkeypatch, error):
    paths, _ = sourced_course
    with monkeypatch.context() as patch:
        unreadable(patch, "course.json", error)
        at = launch_past_setup(paths)
        assert_no_exception(at)
        assert any("course.json" in text and "OneDrive" in text for text in texts(at.error))
        assert not at.tabs  # nothing that says to upload the syllabus again

    at = click(at, "Try again")
    assert_no_exception(at)
    assert at.tabs and not at.error


@pytest.mark.parametrize("name", ["eval-log.json", ".env", "config.json"])
def test_other_unreadable_files_never_show_a_raw_error(sourced_course, monkeypatch, name):
    paths, _ = sourced_course
    paths.env.write_text("LLM_PROVIDER=''\n", encoding="utf-8")
    unreadable(monkeypatch, name, OFFLINE)

    at = launch_past_setup(paths)

    assert_no_exception(at)
    assert not any("unexpected" in text for text in texts(at.error))


def test_a_project_that_cant_be_created_leaves_no_half_made_folder(tmp_path, monkeypatch):
    real = Path.write_text

    def refuse_readme(self, *args, **kwargs):
        if self.name == "README.md":
            raise LOCKED
        return real(self, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "write_text", refuse_readme)
        with pytest.raises(ProjectError, match="OneDrive"):
            init_project(tmp_path, "IS-6640")
    assert not (tmp_path / "IS-6640").exists()

    init_project(tmp_path, "IS-6640")  # so trying again works


# ---- Courses kept somewhere else --------------------------------------------------


def test_a_course_made_in_another_folder_is_listed_next_time(tmp_path, monkeypatch):
    monkeypatch.setattr(project_picker, "DEFAULT_PARENT", tmp_path / "chalk-courses")
    monkeypatch.setattr(project_picker, "LEGACY_PARENT", tmp_path / "none")
    folder = tmp_path / "OneDrive - University of Utah" / "Teaching"
    at = launch()
    inputs = {t.label: t for t in at.text_input}
    inputs["Create it inside"].input(str(folder))
    inputs["Project name"].input("IS-6640")
    click(at, "Create project")

    at = launch()

    assert_no_exception(at)
    assert at.selectbox[0].options == [f"IS-6640 (in {folder})"]
    assert_no_exception(click(at, "Open"))


def test_a_course_folder_from_another_computer_is_skipped_but_kept(tmp_path):
    here = init_project(tmp_path, "here").root
    elsewhere = tmp_path / "other-computer" / "there"
    known_courses.remember(elsewhere)
    known_courses.remember(here)

    assert [paths.root for paths in known_courses.known_courses()] == [here]
    assert json.loads(known_courses.list_path().read_text())["courses"] == [str(here), str(elsewhere)]


@pytest.mark.parametrize("damaged", ["", "[]", '{"courses": 3}', "not json"])
def test_a_damaged_course_list_is_ignored(damaged):
    known_courses.list_path().parent.mkdir(parents=True, exist_ok=True)
    known_courses.list_path().write_text(damaged)

    assert known_courses.known_courses() == []


# ---- Two computers --------------------------------------------------------------


def test_a_conflict_copy_of_the_course_is_pointed_out(sourced_course):
    paths, _ = sourced_course
    assert not any("another copy" in text for text in texts(launch_past_setup(paths).warning))
    for name in ("course-OFFICE-PC.json", "course (1).json"):
        (paths.root / name).write_text("{}")

    assert [p.name for p in conflict_copies(open_project(paths.root))] == ["course (1).json", "course-OFFICE-PC.json"]
    at = launch_past_setup(paths)
    assert_no_exception(at)
    assert any("course-OFFICE-PC.json" in text for text in texts(at.warning))


def test_events_are_logged_again_once_the_log_is_free(tmp_path, monkeypatch):
    log = tmp_path / "eval-log.json"
    with monkeypatch.context() as patch:
        unreadable(patch, "eval-log.json", LOCKED)
        metrics.append_event(log, "rollover", {})
    metrics.append_event(log, "rollover", {})

    assert len(metrics.read_events(log)) == 1
