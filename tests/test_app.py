"""Streamlit smoke/flow tests (PLAN.md task 51) via streamlit.testing.v1.AppTest.

AppTest runs app.py in-process, so these drive the real views against a
real project directory. File uploads aren't driven through AppTest —
the upload logic (ui.upload_view.extract_upload) is tested directly in
test_ui_helpers.py, and upload results are injected via session state.
"""

import datetime as dt
from concurrent.futures import Future
from pathlib import Path

import pytest
from freezegun import freeze_time
from streamlit.testing.v1 import AppTest

from chalk import metrics
from chalk.generation.engine import NO_SOURCES_MESSAGE
from chalk.pipeline import extract_syllabus, save_reviewed_course
from chalk.project import ProjectPaths, init_project, load_course, save_course
from tests.fixtures import docx_builder, md_builder
from ui import project_picker, session
from ui.common import NEEDS_COURSE_MESSAGE
from ui.session import PendingExtraction, TableChoice

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")
pytestmark = pytest.mark.usefixtures("isolated_env")


@pytest.fixture(autouse=True)
def inline_jobs(monkeypatch):
    """Run background jobs (ui/background.py) inline, so a click's result
    is there on the next run. test_background.py covers the real threads."""

    def run_now(fn, *args, **kwargs) -> Future:
        future: Future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as exc:  # noqa: BLE001 - the view reports it, as with a real thread
            future.set_exception(exc)
        return future

    monkeypatch.setattr("ui.background._submit", run_now)


def launch(paths=None, **state) -> AppTest:
    # Generous: each run is fast, but a busy machine (e.g. OneDrive syncing) can stall one.
    at = AppTest.from_file(APP_PATH, default_timeout=180)
    if paths is not None:
        at.session_state[session.PROJECT_ROOT_KEY] = str(paths.root)
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def launch_with_source(paths, **state) -> AppTest:
    """Launch with the `sourced_project` fixture's notes.txt selected on
    the Generate tab, since generation needs a source file."""
    from ui.generate_view import SOURCES_KEY

    return launch(paths, **{SOURCES_KEY: ["notes.txt"]}, **state)


def widget(elements, label: str):
    """The last widget with this label (later tabs render later)."""
    matches = [e for e in elements if e.label == label]
    assert matches, f"no widget labeled {label!r}; have {[e.label for e in elements]}"
    return matches[-1]


def click(at: AppTest, label: str) -> AppTest:
    matches = [b for b in at.button if b.label == label]
    assert matches, f"no button labeled {label!r}; have {[b.label for b in at.button]}"
    return matches[0].click().run()


def texts(elements) -> list[str]:
    return [e.value for e in elements]


def assert_no_exception(at: AppTest) -> None:
    assert not at.exception, [e.value for e in at.exception]


# ---- Launch / project picker ------------------------------------------------------


def test_launch_without_a_project_shows_the_picker():
    at = launch()
    assert_no_exception(at)
    assert at.title[0].value == "Chalk"
    assert {"Open project", "Create project"} <= {b.label for b in at.button}


def test_create_project_from_the_picker_then_see_first_run_setup(tmp_path):
    at = launch()
    inputs = {t.label: t for t in at.text_input}
    inputs["Create it inside"].input(str(tmp_path))
    inputs["Project name"].input("IS-6640-Fall-2027")
    at = click(at, "Create project")

    assert_no_exception(at)
    assert (tmp_path / "IS-6640-Fall-2027" / "config.json").exists()
    assert at.title[0].value == "Welcome to Chalk"


def test_create_project_reads_the_name_on_click_and_confirms(tmp_path):
    at = launch()
    inputs = {t.label: t for t in at.text_input}
    inputs["Create it inside"].input(str(tmp_path))
    inputs["Project name"].input("IS-6640-Fall-2027")

    at = click(at, "Create project")  # no rerun between typing and clicking

    assert_no_exception(at)
    assert (tmp_path / "IS-6640-Fall-2027" / "config.json").exists()
    assert any("Created project IS-6640-Fall-2027" in s.value for s in at.success)


def test_create_project_without_a_name_asks_for_one(tmp_path):
    at = launch()
    {t.label: t for t in at.text_input}["Create it inside"].input(str(tmp_path))

    at = click(at, "Create project")

    assert any("Enter a project name" in w.value for w in at.warning)
    assert list(tmp_path.iterdir()) == []


def test_open_project_without_a_folder_asks_for_one():
    at = click(launch(), "Open project")

    assert any("Enter the project folder" in w.value for w in at.warning)
    assert "Open project" in {b.label for b in at.button}


def test_opening_a_project_confirms_which_one_opened(tmp_project):
    at = launch()
    {t.label: t for t in at.text_input}["Project folder"].input(str(tmp_project.root))

    at = click(at, "Open project")

    assert_no_exception(at)
    assert any(f"Opened project {tmp_project.root.name}" in s.value for s in at.success)


class _FakeDialog:
    """Stands in for the dialog's process: the test decides when it closes."""

    def __init__(self):
        self.started: list = []
        self.done = False
        self.folder = None
        self.cancelled = False


@pytest.fixture
def dialog(monkeypatch):
    fake = _FakeDialog()
    monkeypatch.setattr("ui.folder_picker.is_available", lambda: True)
    monkeypatch.setattr("ui.folder_picker.start", lambda initial, title: fake.started.append(title) or fake)
    monkeypatch.setattr("ui.folder_picker.finished", lambda process: process.done)
    monkeypatch.setattr("ui.folder_picker.chosen_folder", lambda process: process.folder)
    monkeypatch.setattr("ui.folder_picker.cancel", lambda process: setattr(process, "cancelled", True))
    return fake


def _browse(at: AppTest, index: int) -> AppTest:
    """Click the index-th Browse… button (0: Open, 1: Create)."""
    return [b for b in at.button if b.label == "Browse…"][index].click().run()


def _field(at: AppTest, label: str) -> str:
    return {t.label: t for t in at.text_input}[label].value


def _dialog_note_shown(at: AppTest) -> bool:
    return any("Choose a folder in the window that just opened" in i.value for i in at.info)


def test_browse_doesnt_wait_for_the_dialog(dialog):
    at = _browse(launch(), 1)

    assert_no_exception(at)
    assert dialog.started == ["Choose where to create the project"]
    assert _dialog_note_shown(at)
    assert all(b.disabled for b in at.button if b.label == "Browse…")


def test_browse_fills_the_create_it_inside_field_then_creates_there(tmp_path, dialog):
    at = _browse(launch(), 1)
    dialog.done, dialog.folder = True, str(tmp_path)
    at = at.run()

    assert _field(at, "Create it inside") == str(tmp_path)
    assert not _dialog_note_shown(at)
    assert not any(b.disabled for b in at.button if b.label == "Browse…")

    {t.label: t for t in at.text_input}["Project name"].input("IS-6640-Fall-2027")
    at = click(at, "Create project")

    assert_no_exception(at)
    assert (tmp_path / "IS-6640-Fall-2027" / "config.json").exists()


def test_browse_fills_the_project_folder_field(tmp_project, dialog):
    at = _browse(launch(), 0)
    dialog.done, dialog.folder = True, str(tmp_project.root)

    at = at.run()

    assert dialog.started == ["Choose the course project folder"]
    assert _field(at, "Project folder") == str(tmp_project.root)


def test_cancelled_browse_keeps_what_was_typed(dialog):
    at = _browse(launch(), 1)
    dialog.done = True

    at = at.run()

    assert_no_exception(at)
    assert _field(at, "Create it inside") == str(project_picker.DEFAULT_PARENT)
    assert not _dialog_note_shown(at)


def test_cancel_button_closes_an_open_dialog(dialog):
    at = click(_browse(launch(), 1), "Cancel")

    assert_no_exception(at)
    assert dialog.cancelled
    assert not _dialog_note_shown(at)
    assert not any(b.disabled for b in at.button if b.label == "Browse…")


def test_a_dialog_that_cant_open_says_to_type_the_path(monkeypatch):
    monkeypatch.setattr("ui.folder_picker.is_available", lambda: True)
    monkeypatch.setattr("ui.folder_picker.start", lambda initial, title: None)

    at = _browse(launch(), 0)

    assert_no_exception(at)
    assert any("couldn't open" in w.value for w in at.warning)


def test_no_browse_buttons_when_the_folder_dialog_is_unavailable(monkeypatch):
    monkeypatch.setattr("ui.folder_picker.is_available", lambda: False)

    at = launch()

    assert "Browse…" not in {b.label for b in at.button}
    assert {"Open project", "Create project"} <= {b.label for b in at.button}


def test_opening_a_folder_that_is_not_a_project_shows_a_plain_error(tmp_path):
    at = launch()
    {t.label: t for t in at.text_input}["Project folder"].input(str(tmp_path))
    at = click(at, "Open project")
    assert "isn't a Chalk course project" in at.error[0].value


def test_a_session_project_that_disappeared_falls_back_to_the_picker(tmp_path):
    at = launch(ProjectPaths(tmp_path / "gone"))
    assert "isn't a Chalk course project" in at.error[0].value
    assert "Open project" in {b.label for b in at.button}


# ---- First-run setup / Settings ------------------------------------------------------


def test_first_run_setup_can_be_skipped(tmp_project):
    at = launch(tmp_project)
    assert at.title[0].value == "Welcome to Chalk"

    at = click(at, "Skip for now")

    assert_no_exception(at)
    assert [t.label for t in at.tabs] == [
        "Build",
        "Upload",
        "Review",
        "Rollover",
        "Generate",
        "Drafts",
        "Export",
        "Grading Assistant",
        "Settings",
        "AI Provider",
        "Metrics",
        "More settings",
    ]
    assert "Provider: Not configured" in at.caption[-1].value


def test_jump_to_opens_the_generate_tab_with_the_content_type_selected(saved_project):
    at = launch(saved_project)

    widget(at.selectbox, "Jump to").select("generate-rubric")
    at = at.run()

    assert_no_exception(at)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Generate"
    assert widget(at.selectbox, "Content type").value == "rubric"
    assert widget(at.selectbox, "Jump to").value is None


def test_jump_to_opens_a_tab_without_a_course(project):
    at = launch(project)

    widget(at.selectbox, "Jump to").select("grade-submission")
    at = at.run()

    assert_no_exception(at)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Grading Assistant"


def test_first_run_setup_validates_then_saves_for_every_course(tmp_project, monkeypatch):
    from chalk.saved_provider import read_saved_provider
    from ui.provider_form import SAVED_EVERYWHERE

    calls = []
    monkeypatch.setattr(
        "chalk.config.complete", lambda prompt, max_tokens=5: calls.append(prompt) or {}
    )
    at = launch(tmp_project)
    at.radio[0].set_value("Local model (Ollama)")
    at = click(at.run(), "Test connection and continue")

    assert_no_exception(at)
    assert calls
    assert read_saved_provider()["LLM_BASE_URL"] == "http://localhost:11434/v1"
    assert not tmp_project.env.exists()  # nothing in a plain file
    assert SAVED_EVERYWHERE in texts(at.success)
    assert "Provider: Local model llama3.1:70b" in at.caption[-1].value


def test_a_new_course_skips_setup_once_a_key_is_saved(tmp_project):
    from chalk.saved_provider import save_provider

    save_provider({"LLM_PROVIDER": "openai", "LLM_API_KEY": "sk-saved", "LLM_BASE_URL": "", "LLM_MODEL": "gpt-4o"})
    at = launch(tmp_project)

    assert_no_exception(at)
    assert "Test connection and continue" not in {b.label for b in at.button}
    assert "Provider: OpenAI gpt-4o" in at.caption[-1].value


def test_first_run_setup_shows_the_provider_error_and_writes_nothing(tmp_project, monkeypatch):
    from chalk.errors import LLMProviderError

    def _reject(prompt, max_tokens=5):
        raise LLMProviderError(
            "The OpenAI API key was not accepted. Check it at platform.openai.com and try again."
        )

    monkeypatch.setattr("chalk.config.complete", _reject)
    at = launch(tmp_project)
    at.text_input[0].input("sk-bad")
    at = click(at.run(), "Test connection and continue")

    assert "The OpenAI API key was not accepted" in at.error[0].value
    assert not tmp_project.env.exists()


def test_first_run_setup_requires_a_key_for_hosted_providers(tmp_project):
    at = click(launch(tmp_project), "Test connection and continue")
    assert "Paste your OpenAI API key" in at.error[0].value


def test_settings_keeps_the_saved_key_when_left_blank_and_switches_model(project, monkeypatch):
    monkeypatch.setattr("chalk.config.complete", lambda prompt, max_tokens=5: {})
    at = launch(project)
    widget(at.selectbox, "Model").set_value("gpt-4o-mini")
    at = click(at.run(), "Test connection and save")

    from chalk.config import read_env
    from chalk.saved_provider import read_saved_provider
    from ui.provider_form import SAVED_EVERYWHERE

    assert_no_exception(at)
    saved = read_saved_provider()
    assert saved["LLM_API_KEY"] == "sk-test"  # the course's key, kept
    assert saved["LLM_MODEL"] == "gpt-4o-mini"
    assert read_env(project.env) == {}  # moved out of the course's plain-text file
    assert SAVED_EVERYWHERE in texts(at.success)


def test_settings_saves_a_model_typed_under_other_model(project, monkeypatch):
    from chalk.config import OTHER_MODEL

    tested = []
    monkeypatch.setattr("chalk.config.complete", lambda prompt, max_tokens=5: tested.append(prompt) or {})
    at = launch(project)
    widget(at.selectbox, "Model").set_value(OTHER_MODEL)
    at = at.run()
    assert any("unknown" in caption for caption in texts(at.caption))  # no cost rate for it
    widget(at.text_input, "Model name").input("gpt-5-mini")
    at = click(at.run(), "Test connection and save")

    from chalk.saved_provider import read_saved_provider

    assert_no_exception(at)
    assert tested  # Test connection checked the typed model
    assert read_saved_provider()["LLM_MODEL"] == "gpt-5-mini"


def test_settings_opens_on_other_model_for_a_saved_model_not_in_the_list(tmp_project):
    from chalk.config import OTHER_MODEL
    from chalk.saved_provider import save_provider

    save_provider({"LLM_PROVIDER": "openai", "LLM_API_KEY": "sk-saved", "LLM_BASE_URL": "", "LLM_MODEL": "gpt-5"})
    at = launch(tmp_project)

    assert_no_exception(at)
    assert widget(at.selectbox, "Model").value == OTHER_MODEL
    assert widget(at.text_input, "Model name").value == "gpt-5"


def test_settings_needs_a_name_under_other_model(project):
    from chalk.config import OTHER_MODEL

    at = launch(project)
    widget(at.selectbox, "Model").set_value(OTHER_MODEL)
    at = click(at.run(), "Test connection and save")

    assert any("Type the model's name" in error for error in texts(at.error))


# ---- Tab gating --------------------------------------------------------------------


def test_gated_tabs_redirect_until_a_course_exists(project):
    at = launch(project)
    assert_no_exception(at)
    assert texts(at.info).count(NEEDS_COURSE_MESSAGE) == 3
    assert "course.json" not in NEEDS_COURSE_MESSAGE  # professors don't know the file
    [style] = at.get("html")
    for position in (3, 4, 6):  # Rollover, Generate, Export are dimmed under Build
        assert f'.st-key-chalk_build_tab [data-testid="stTab"]:nth-of-type({position}) {{opacity: 0.45;}}' in style.proto.body
    assert ".st-key-chalk_settings_tab" not in style.proto.body  # Metrics only reads the cost log
    assert "nth-of-type(1) {opacity" not in style.proto.body


def test_metrics_shows_ai_cost_before_a_course_is_saved(project):
    # An AI PDF read is charged even when it fails, so there can be a cost with no course yet.
    metrics.append_event(project.eval_log, "generation", {"content_type": "pdf_syllabus_reading", "cost_usd": 0.2622})
    metrics.append_event(project.eval_log, "extraction_error", {"filename": "a.pdf", "error_type": "ExtractionError"})

    at = launch(project, **{session.ACTIVE_TAB_KEY: "Metrics"})

    assert_no_exception(at)
    values = {m.label: m.value for m in at.metric}
    assert "$0.2622" in values.values()
    assert values["Extraction errors"] == "1"


def test_go_to_upload_opens_the_upload_tab(project):
    at = launch(project, **{session.ACTIVE_TAB_KEY: "Generate"})
    [button] = [b for b in at.button if b.key == "needs-course-Generate"]
    at = button.click().run()
    assert_no_exception(at)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Upload"


def test_tabs_are_not_dimmed_once_a_course_is_saved(saved_project):
    [style] = launch(saved_project).get("html")
    assert "opacity" not in style.proto.body


# ---- Switching course --------------------------------------------------------------


def test_switch_course_goes_back_to_the_projects_list(saved_project):
    at = launch(saved_project, chalk_course_state="kept for this course")
    at = click(at, "All courses")
    assert_no_exception(at)
    assert "Open an existing course" in [h.value for h in at.subheader]
    assert "chalk_course_state" not in at.session_state  # nothing carries over to the next course
    assert session.PROJECT_ROOT_KEY not in at.session_state


def test_switch_course_waits_for_running_ai_work(saved_project):
    from concurrent.futures import Future

    from ui import background

    running = background.Job("Generating a draft", Future(), 0.0, tab="Generate")
    at = launch(saved_project, **{background._JOBS_KEY: {"generate": running}})
    [button] = [b for b in at.button if b.label == "All courses"]
    assert button.disabled


def test_unreadable_course_json_is_reported_not_raised(project):
    project.course_json.write_text("{not json", encoding="utf-8")
    at = launch(project)
    assert_no_exception(at)
    assert "couldn't read this course's saved details (course.json)" in at.error[0].value


def test_unexpected_errors_in_a_tab_are_contained(saved_project, monkeypatch):
    def _boom(*args):
        raise RuntimeError("kaboom")

    monkeypatch.setattr("ui.metrics_view.render", _boom)
    at = launch(saved_project)

    assert_no_exception(at)
    assert any("Something unexpected went wrong (RuntimeError)" in e.value for e in at.error)
    assert "Rollover" in [t.label for t in at.tabs]


# ---- Upload / Review ------------------------------------------------------------------


def _pending(project, tmp_path, builder, name, *, acknowledged=None):
    syllabus = builder(tmp_path / name)
    course_data, consistency = extract_syllabus(project, syllabus)
    ack = consistency.passed if acknowledged is None else acknowledged
    return PendingExtraction(course_data, consistency, ack)


def test_failed_consistency_check_blocks_review_until_continue_anyway(project, tmp_path):
    pending = _pending(
        project, tmp_path, docx_builder.build_syllabus_with_term_mismatch, "bad.docx"
    )
    at = launch(project, chalk_pending_extraction=pending)

    assert any("Term and schedule don't match" in warning for warning in texts(at.warning))
    assert "Resolve the term/schedule warning on the Upload tab first." in texts(at.info)

    at = click(at, "Continue anyway")

    assert_no_exception(at)
    assert metrics.read_events_by_type(project.eval_log, "consistency_check_override")
    assert "Confirm and save" in {b.label for b in at.button}


def test_cancelling_a_failed_consistency_check_discards_the_extraction(project, tmp_path):
    pending = _pending(
        project, tmp_path, docx_builder.build_syllabus_with_term_mismatch, "bad.docx"
    )
    at = click(launch(project, chalk_pending_extraction=pending), "Cancel")
    assert at.session_state["chalk_pending_extraction"] is None


def test_table_picker_resolves_an_ambiguous_upload(project, tmp_path):
    upload = md_builder.build_syllabus_with_multiple_candidate_tables(tmp_path / "two.md")
    choice = TableChoice(upload, ["Week | Dates / 1 | first", "Week | Dates / 1 | Duplicate"])
    at = launch(project, chalk_table_choice=choice)
    assert any("Multiple possible schedule tables" in warning for warning in texts(at.warning))

    at.radio[0].set_value(1)
    at = click(at.run(), "Use this table")

    assert_no_exception(at)
    pending = at.session_state["chalk_pending_extraction"]
    assert pending.course_data.weeks[0].topics == ["Duplicate table for ambiguity test"]
    assert at.session_state["chalk_table_choice"] is None



def test_continue_anyway_opens_the_review_tab(project, tmp_path):
    pending = _pending(
        project, tmp_path, docx_builder.build_syllabus_with_term_mismatch, "bad.docx"
    )
    at = launch(project, chalk_pending_extraction=pending)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Upload"

    at = click(at, "Continue anyway")

    assert at.session_state[session.ACTIVE_TAB_KEY] == "Review"


def test_extraction_opens_the_review_tab(project, tmp_path):
    upload = md_builder.build_syllabus_with_multiple_candidate_tables(tmp_path / "two.md")
    choice = TableChoice(upload, ["Week | Dates / 1 | first", "Week | Dates / 1 | Duplicate"])

    at = click(launch(project, chalk_table_choice=choice), "Use this table")

    assert_no_exception(at)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Review"


def test_failed_extraction_stays_on_the_upload_tab(project, tmp_path):
    upload = md_builder.build_syllabus_with_no_schedule_table(tmp_path / "bad.md")
    choice = TableChoice(upload, ["a", "b"])

    at = click(launch(project, chalk_table_choice=choice), "Use this table")

    assert at.error
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Upload"

def test_a_failed_read_is_cleared_once_a_read_succeeds(project, tmp_path):
    bad = TableChoice(md_builder.build_syllabus_with_no_schedule_table(tmp_path / "bad.md"), ["a", "b"])
    at = click(launch(project, chalk_table_choice=bad), "Use this table")
    assert at.error
    at = at.run()
    assert at.error  # stays while the instructor decides what to try next

    good = md_builder.build_syllabus_with_multiple_candidate_tables(tmp_path / "two.md")
    at.session_state["chalk_table_choice"] = TableChoice(good, ["Week | Dates / 1 | first", "b"])
    at = click(at.run(), "Use this table")
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Review"
    at.session_state[session.ACTIVE_TAB_KEY] = "Upload"
    at = at.run()

    assert_no_exception(at)
    assert not at.error


def test_table_picker_can_be_cancelled(project, tmp_path):
    choice = TableChoice(tmp_path / "x.md", ["a", "b"])
    at = click(launch(project, chalk_table_choice=choice), "Cancel")
    assert at.session_state["chalk_table_choice"] is None


def test_review_then_confirm_and_save_writes_course_json_and_brief(project, tmp_path):
    pending = _pending(project, tmp_path, md_builder.build_minimal_syllabus, "s.md")
    at = launch(project, chalk_pending_extraction=pending)
    assert "Newly extracted — not saved yet." in texts(at.caption)
    assert "IS 4490 Emerging Technologies" in [s.value for s in at.subheader]

    at.number_input[0].set_value(4)
    at = at.run()
    assert any("rollover will add 2 week(s)" in i for i in texts(at.info))
    at = click(at, "Confirm and save")

    assert_no_exception(at)
    assert load_course(project).course.duration_weeks == 4
    assert project.course_brief.exists()
    assert any(s.startswith("Saved the course and updated the course brief. Next, roll it over") for s in texts(at.success))
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Rollover"


def test_discard_drops_the_unsaved_extraction_and_keeps_the_saved_course(saved_project, tmp_path):
    saved_title = load_course(saved_project).course.title
    pending = _pending(saved_project, tmp_path, docx_builder.build_minimal_syllabus, "new.docx")
    at = launch(saved_project, chalk_pending_extraction=pending)
    assert "Newly extracted — not saved yet." in texts(at.caption)

    at = click(at, "Discard")

    assert_no_exception(at)
    assert at.session_state[session._PENDING_EXTRACTION_KEY] is None
    assert "Discarded the new extraction. The saved course is unchanged." in texts(at.success)
    assert "Showing the saved course." in texts(at.caption)
    assert load_course(saved_project).course.title == saved_title


def test_discard_is_only_offered_for_an_unsaved_extraction(saved_project):
    assert "Discard" not in [b.label for b in launch(saved_project).button]


def _save_course_missing_details(project, tmp_path):
    course_data, _ = extract_syllabus(project, md_builder.build_minimal_syllabus(tmp_path / "s.md"))
    blank = course_data.course.model_copy(update={"section": "", "credits": None, "instructor": ""})
    save_course(project, course_data.model_copy(update={"course": blank}))


def test_review_lets_the_instructor_fill_in_missing_details(project, tmp_path):
    _save_course_missing_details(project, tmp_path)
    at = launch(project)
    assert "Blank fields weren't found in the syllabus — fill them in here." in texts(at.caption)

    widget(at.text_input, "Section").set_value("001")
    widget(at.text_input, "Credits").set_value("3")
    widget(at.text_input, "Instructor").set_value("Matt Pecsok")
    at = click(at.run(), "Confirm and save")

    assert_no_exception(at)
    course = load_course(project).course
    assert (course.section, course.credits, course.instructor) == ("001", 3, "Matt Pecsok")


def test_review_explains_the_section_and_class_time_fields(project, tmp_path):
    # Nov 9 UAT: "Meeting pattern - what is that?"
    _save_course_missing_details(project, tmp_path)
    at = launch(project)

    class_time = widget(at.text_input, "Class days and time")
    assert class_time.placeholder.startswith("e.g.")
    assert "Class meets on" in class_time.help
    assert "IS 6640-001" in widget(at.text_input, "Section").help


def test_review_rejects_non_numeric_credits(project, tmp_path):
    _save_course_missing_details(project, tmp_path)
    at = launch(project)

    widget(at.text_input, "Credits").set_value("three")
    at = click(at.run(), "Confirm and save")

    assert any("Credits must be a number like 3 or 1.5" in e for e in texts(at.error))
    assert load_course(project).course.credits is None


def test_review_accepts_one_and_a_half_credits(project, tmp_path):
    _save_course_missing_details(project, tmp_path)
    at = launch(project)

    widget(at.text_input, "Credits").set_value("1.5")
    at = click(at.run(), "Confirm and save")

    assert_no_exception(at)
    assert load_course(project).course.credits == 1.5


def test_review_shows_the_saved_course_when_nothing_is_pending(saved_project):
    at = launch(saved_project)
    assert "Showing the saved course." in texts(at.caption)
    assert "Upload a syllabus" not in texts(at.info)


def test_review_handles_a_course_without_objectives_or_assessments(project, tmp_path):
    course_data, _ = extract_syllabus(project, md_builder.build_minimal_syllabus(tmp_path / "s.md"))
    save_course(
        project,
        course_data.model_copy(
            update={"learning_objectives": [], "assessments": [], "university_dates": []}
        ),
    )
    at = launch(project)
    assert texts(at.caption).count("None found in the syllabus.") == 2


def test_review_warns_when_assessment_weights_do_not_add_up(project, tmp_path):
    from chalk.models import Assessment

    course_data, _ = extract_syllabus(project, md_builder.build_minimal_syllabus(tmp_path / "s.md"))
    save_course(project, course_data.model_copy(update={"assessments": [Assessment(name="Labs", weight=0.4)]}))
    at = launch(project)
    assert any("add up to 40%, not 100%" in w for w in texts(at.warning))


def test_other_tabs_warn_while_a_new_extraction_is_unsaved(saved_project, tmp_path):
    pending = _pending(saved_project, tmp_path, md_builder.build_minimal_syllabus, "new.md")
    at = launch(saved_project, chalk_pending_extraction=pending)

    warnings = [w for w in texts(at.warning) if "haven't saved it yet" in w]
    assert len(warnings) == 3  # Rollover, Generate, Export
    assert "Confirm and save" in warnings[0]


def test_no_unsaved_warning_once_nothing_is_pending(saved_project):
    assert not any("haven't saved it yet" in w for w in texts(launch(saved_project).warning))


def test_review_without_any_course_asks_for_an_upload(project):
    assert "Upload and extract a syllabus first." in texts(launch(project).info)


# ---- Rollover -------------------------------------------------------------------------


def test_rollover_preview_then_confirm_writes_files(saved_project):
    at = launch(saved_project)
    assert widget(at.selectbox, "Target term").value == "Fall 2027"

    at = click(at, "Preview rollover")
    assert_no_exception(at)
    assert any("Rollover preview: IS 4490 (2 weeks) → Fall 2027" in s.value for s in at.subheader)
    assert any("Syllabus (Markdown): `outputs/syllabus.md`" in m.value for m in at.markdown)

    at = click(at, "Confirm rollover")

    assert_no_exception(at)
    assert "Rollover complete. Previous versions were archived." in texts(at.success)
    # Next step: Export, where the Canvas page is ready to copy (Nov 10 UAT).
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Export"
    assert any("copy the Canvas page from the box under Canvas syllabus page" in s for s in texts(at.success))
    # Grouped and plainly named, as on the Export tab, and opened where they are (Dec 9 UAT).
    buttons = [b.label for b in at.button]
    assert {"Syllabus (Markdown)", "Course brief"} <= set(buttons)
    assert "Canvas syllabus page (HTML)" not in buttons
    assert not [label for label in buttons if label.startswith(("Open outputs/", "Open course.json"))]
    assert load_course(saved_project).course.term == "Fall 2027"
    assert saved_project.syllabus_output("markdown").exists()


def test_rollover_preview_can_be_cancelled(saved_project):
    at = click(click(launch(saved_project), "Preview rollover"), "Cancel")
    assert at.session_state["chalk_rollover_plan"] is None
    assert not saved_project.syllabus_output("markdown").exists()


def test_rollover_to_a_term_missing_from_the_calendar(saved_project):
    at = launch(saved_project)
    widget(at.selectbox, "Target term").set_value("Another term (not in the calendar)")
    at = at.run()
    assert any("That term isn't in the calendar data yet" in i for i in texts(at.info))
    widget(at.text_input, "Term name").input("Fall 2099")
    at.date_input[0].set_value(dt.date(2099, 8, 24))
    at = click(at.run(), "Preview rollover")

    assert_no_exception(at)
    assert any("→ Fall 2099" in s.value for s in at.subheader)


def test_lengthening_offers_ai_drafts_and_shows_the_flags(saved_project):
    at = launch(saved_project)
    widget(at.number_input, "Duration (weeks)").set_value(9)
    at = at.run()
    checkbox = at.checkbox[0]
    assert checkbox.value is True  # a provider is configured
    checkbox.uncheck()
    at = click(at.run(), "Preview rollover")

    assert_no_exception(at)
    warnings = texts(at.warning)
    assert any("Course length changed from 2 to 9 weeks" in w for w in warnings)
    assert any("covers Week 8's class days, so Week 8 and the weeks after it move a week later" in w for w in warnings)


def test_a_row_per_meeting_schedule_starts_with_its_own_meeting_days(project, tmp_path):
    """IS 4440's meeting pattern is only on a "Time:" line, so it's blank;
    the picker starts from the days the schedule's rows fall on."""
    from tests.fixtures import docx_builder

    course_data, _ = extract_syllabus(project, docx_builder.build_twice_weekly_syllabus(tmp_path / "t.docx"))
    blank_pattern = course_data.course.model_copy(update={"meeting_pattern": ""})
    save_reviewed_course(project, course_data.model_copy(update={"course": blank_pattern}))
    at = launch(project)

    picker = widget(at.multiselect, "Class meets on")
    assert picker.value == ["Tue", "Thu"]
    assert "a row per class meeting (Tue/Thu)" in picker.help


def test_meeting_days_and_break_toggles_narrow_the_flags(saved_project):
    at = launch(saved_project)
    widget(at.number_input, "Duration (weeks)").set_value(9)
    at = at.run()
    at.checkbox[0].uncheck()
    widget(at.multiselect, "Class meets on").set_value(["Tue", "Thu"])
    fall_break = next(t for t in at.toggle if t.label.startswith("Class takes Fall Break off"))
    assert fall_break.value is True
    fall_break.set_value(False)
    at = click(at.run(), "Preview rollover")

    assert_no_exception(at)
    warnings = texts(at.warning)
    assert not any("confirm Week 8 timing" in w for w in warnings)
    assert any("meets through Fall Break" in w for w in warnings)


def test_rollover_errors_are_shown_plainly(saved_project):
    (saved_project.source_dir / "syllabus.md").unlink()
    at = click(click(launch(saved_project), "Preview rollover"), "Confirm rollover")
    assert any("original syllabus" in e.value for e in at.error)


# ---- Generate / Export / Metrics ----------------------------------------------------------


@pytest.fixture
def llm(monkeypatch):
    calls = []

    def _complete(prompt, system="", max_tokens=2000, on_text=None):
        calls.append(prompt)
        return {
            "text": f"## Questions\nQ1. Draft number {len(calls)}",
            "input_tokens": 1000,
            "output_tokens": 500,
        }

    monkeypatch.setattr("chalk.generation.engine.complete", _complete)
    return calls


def test_generate_asks_for_a_provider_when_none_is_configured(saved_project):
    saved_project.env.unlink()
    at = launch(saved_project, chalk_setup_skipped=True)
    assert "Connect an AI provider under Settings → AI Provider to generate content." in texts(at.info)


def test_generate_without_source_materials_asks_for_one(saved_project):
    at = launch(saved_project)
    assert "No source materials added yet" in " ".join(texts(at.caption))
    assert NO_SOURCES_MESSAGE in texts(at.info)
    assert widget(at.button, "Generate").disabled


def test_generate_waits_until_a_source_is_selected(sourced_project):
    at = launch(sourced_project)
    assert NO_SOURCES_MESSAGE in texts(at.info)
    assert widget(at.button, "Generate").disabled
    assert any("at least one source material" in w for w in texts(at.warning))

    widget(at.multiselect, "Source materials to use *").set_value(["notes.txt"])
    at = at.run()

    assert any(c.startswith("Estimated cost: up to ~$") for c in texts(at.caption))
    assert not widget(at.button, "Generate").disabled


def test_generate_lists_source_materials_except_the_syllabus(saved_project):
    (saved_project.source_dir / "ch3.txt").write_text("notes", encoding="utf-8")
    at = launch(saved_project)
    assert widget(at.multiselect, "Source materials to use *").options == ["ch3.txt"]


def test_generate_review_then_save(sourced_project, llm):
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Week").set_value(2)
    at = click(at.run(), "Generate")

    assert_no_exception(at)
    assert any("Draft for review — Quiz, Week 2" in s.value for s in at.subheader)
    assert not (sourced_project.outputs_dir / "quizzes" / "week-2-quiz.docx").exists()

    at = click(at, "Save")

    # Saved in the course folder as Word; the Markdown is Chalk's working copy (Dec 9 UAT).
    assert_no_exception(at)
    assert (sourced_project.outputs_dir / "quizzes" / "week-2-quiz.docx").exists()
    assert not list((sourced_project.outputs_dir / "quizzes").rglob("*.md"))
    working_copy = sourced_project.drafts_dir / "quizzes" / "week-2-quiz.md"
    assert "Draft number 1" in working_copy.read_text(encoding="utf-8")
    assert any(s.startswith("Saved outputs/quizzes/week-2-quiz.docx in this course's folder.") for s in texts(at.success))


def test_a_quiz_draft_can_be_exported_as_word_or_pdf(sourced_project, llm):
    at = click(launch_with_source(sourced_project), "Generate")

    assert_no_exception(at)
    assert widget(at.selectbox, "File type").options == ["Word (.docx)", "PDF (.pdf)", "Markdown (.md)"]
    widget(at.selectbox, "File type").set_value("PDF (.pdf)")
    assert_no_exception(at.run())


def test_slide_drafts_have_no_document_export(saved_project):
    (saved_project.outputs_dir / "slides" / "week-1-slides.md").write_text("---\ntitle: W1\n---\n", encoding="utf-8")
    at = launch(saved_project)
    assert_no_exception(at)
    assert draft_titles(at) == ["Week 1 — Slides"]
    assert "File type" not in [s.label for s in at.selectbox]
def test_mixed_quiz_asks_for_the_split_and_sends_it(sourced_project, llm):
    at = launch_with_source(sourced_project)
    assert "Multiple-choice questions" not in {n.label for n in at.number_input}
    widget(at.number_input, "Multiple choice").set_value(4)
    widget(at.number_input, "Short answer").set_value(1)
    at = click(at.run(), "Generate")

    assert_no_exception(at)
    assert "Generate 5 questions in mixed (exactly 4 multiple choice and 1 short answer) format." in llm[0]


@pytest.mark.parametrize(
    ("quiz_format", "count_label", "hidden"),
    [
        ("short answer", "Short-answer questions", {"Multiple choice", "Short answer"}),
        ("multiple choice", "Multiple-choice questions", {"Multiple choice", "Short answer"}),
    ],
)
def test_single_format_quiz_asks_for_one_count_named_for_it(saved_project, quiz_format, count_label, hidden):
    at = launch(saved_project)
    widget(at.selectbox, "Format").set_value(quiz_format)
    at = at.run()
    labels = {n.label for n in at.number_input}
    assert count_label in labels
    assert not labels & hidden


def test_regenerate_needs_confirmation_and_replaces_the_draft(sourced_project, llm):
    at = click(click(launch_with_source(sourced_project), "Generate"), "Regenerate")
    assert any("This makes another paid call" in w for w in texts(at.warning))
    assert len(llm) == 1

    at = click(at, "Keep this draft")
    assert "Regenerate" in {b.label for b in at.button}

    at = click(click(at, "Regenerate"), "Yes, regenerate")

    assert_no_exception(at)
    assert len(llm) == 2
    assert any("Draft number 2" in m.value for m in at.markdown)


def test_discarding_a_draft_writes_nothing(sourced_project, llm):
    at = click(click(launch_with_source(sourced_project), "Generate"), "Discard")
    assert at.session_state["chalk_draft"] is None
    assert not list((sourced_project.outputs_dir / "quizzes").iterdir())


def test_overwriting_needs_the_checkbox(sourced_project, llm):
    (sourced_project.outputs_dir / "quizzes" / "week-1-quiz.md").write_text("old", encoding="utf-8")
    at = launch_with_source(sourced_project)

    assert any("A quiz already exists for Week 1." in w for w in texts(at.warning))
    assert widget(at.button, "Generate").disabled
    widget(at.checkbox, "Yes — archive the old version and generate a new one").check()
    assert not widget(at.run().button, "Generate").disabled


def draft_titles(at: AppTest) -> list[str]:
    """Drafts-tab expanders (the Generate tab has one of its own)."""
    return [e.label for e in at.expander if " — " in e.label]


def test_drafts_tab_explains_when_nothing_is_saved(saved_project):
    at = launch(saved_project)
    assert "No saved drafts yet. Generate one on the Generate tab and click Save." in texts(at.info)


def test_a_saved_draft_appears_on_the_drafts_tab(sourced_project, llm):
    at = click(click(launch_with_source(sourced_project), "Generate"), "Save")
    (sourced_project.drafts_dir / "quizzes" / ".archive").mkdir()
    (sourced_project.drafts_dir / "quizzes" / ".archive" / "week-1-quiz-20261001-101500.md").write_text(
        "old", encoding="utf-8"
    )
    at = at.run()

    assert_no_exception(at)
    assert draft_titles(at) == ["Week 1 — Quiz"]
    assert any("Draft number 1" in m.value for m in at.markdown)
    assert any("in outputs/quizzes/ · 1 earlier version kept" in c for c in texts(at.caption))
    assert "Open week-1-quiz.docx" in [b.label for b in at.button]


def test_a_draft_can_be_saved_as_another_file_type(sourced_project, llm):
    at = click(click(launch_with_source(sourced_project), "Generate"), "Save")
    widget(at.selectbox, "File type").set_value("PDF (.pdf)")
    at = click(at.run(), "Save to the course folder")

    assert_no_exception(at)
    pdf = sourced_project.outputs_dir / "quizzes" / "week-1-quiz.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")
    assert {"Open week-1-quiz.docx", "Open week-1-quiz.pdf"} <= {b.label for b in at.button}


def test_drafts_tab_filters_by_type(saved_project):
    out = saved_project.outputs_dir
    (out / "quizzes" / "week-2-quiz.md").write_text("quiz", encoding="utf-8")
    (out / "discussions" / "week-2-discussion.md").write_text("talk", encoding="utf-8")
    at = launch(saved_project)
    assert draft_titles(at) == ["Week 2 — Quiz", "Week 2 — Discussion prompts"]

    widget(at.selectbox, "Show").set_value("Discussion prompts")
    at = at.run()

    assert draft_titles(at) == ["Week 2 — Discussion prompts"]


def test_deleting_a_draft_needs_the_checkbox_and_archives_it(saved_project):
    quiz = saved_project.drafts_dir / "quizzes" / "week-2-quiz.md"
    quiz.parent.mkdir(parents=True)
    quiz.write_text("quiz", encoding="utf-8")
    at = launch(saved_project)
    assert widget(at.button, "Delete").disabled

    widget(at.checkbox, "Yes — delete this draft (it moves to .archive/)").check()
    at = click(at.run(), "Delete")

    assert_no_exception(at)
    assert not quiz.exists()
    assert len(list((quiz.parent / ".archive").iterdir())) == 1
    assert draft_titles(at) == []
    assert "No saved drafts yet. Generate one on the Generate tab and click Save." in texts(at.info)


def test_assignment_drafts_download_as_word_by_default(saved_project):
    (saved_project.outputs_dir / "assignments" / "lab-3-assignment.md").write_text(
        "# Lab 3\n\nBuild a VLAN.", encoding="utf-8"
    )
    at = launch(saved_project)

    assert_no_exception(at)
    assert draft_titles(at) == ["Lab 3 — Assignment creator / enhancer"]
    assert widget(at.selectbox, "File type").value == "Word (.docx)"


def test_rubric_waits_for_assignment_details(sourced_project, llm):
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("rubric")
    at = at.run()
    assert (
        "To generate, fill in the required fields (marked *): Assignment name; Assignment description."
        in texts(at.warning)
    )
    assert widget(at.button, "Generate").disabled

    widget(at.text_input, "Assignment name *").input("Lab 3")
    widget(at.text_area, "Assignment description *").input("Build two VLANs.")
    at = click(at.run(), "Generate")

    assert_no_exception(at)
    assert "Build two VLANs." in llm[0]


def test_slides_draft_is_shown_as_markdown_source(sourced_project, llm):
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("slides")
    at = click(at.run(), "Generate")
    assert any(c.value.startswith("---\ntitle:") for c in at.code)


def test_generation_errors_are_shown_plainly(sourced_project, monkeypatch):
    from chalk.errors import LLMProviderError

    def _down(prompt, system="", max_tokens=2000, on_text=None):
        raise LLMProviderError("Could not reach the LLM provider. Check your connection.")

    monkeypatch.setattr("chalk.generation.engine.complete", _down)
    at = click(launch_with_source(sourced_project, **{session.ACTIVE_TAB_KEY: "Generate"}), "Generate")
    assert any("Could not reach the LLM provider" in e.value for e in at.error)


def test_opening_a_file_that_cant_be_opened_shows_where_it_is(saved_project, monkeypatch):
    opened = []
    monkeypatch.setattr("ui.common.open_file", lambda path: opened.append(path) or False)
    at = click(launch(saved_project), "Rebuild the Canvas page and course brief")

    at = click(at, "Course brief")

    assert_no_exception(at)
    assert opened == [saved_project.course_brief]
    assert f"Open this file in File Explorer or Finder: `{saved_project.course_brief}`" in texts(at.info)


def test_export_lists_outputs_and_shows_canvas_html(saved_project):
    at = click(launch(saved_project), "Rebuild the Canvas page and course brief")

    assert_no_exception(at)
    assert "Rebuilt the Canvas syllabus page and the course brief from the saved course." in texts(at.success)
    assert "Download everything (.zip)" in [el.proto.label for el in at.get("download_button")]
    buttons = [b.label for b in at.button]
    assert "Course brief" in buttons
    assert "Canvas syllabus page (HTML)" not in buttons
    assert at.code[0].value.startswith("<!-- Generated by Chalk")
    steps = [m.value for m in at.markdown if "Update Syllabus" in m.value]
    assert steps and "**View**, then **HTML Editor**" in steps[0]
    [preview] = [e for e in at.expander if e.label == "Preview: how it will look in Canvas"]
    preview_body = "".join(child.proto.body for child in preview.children.values() if hasattr(child.proto, "body"))
    assert "Detailed Syllabus" in preview_body
    assert ".kl_emta #kl_banner h2" in preview_body  # the preview stands in for the DesignPLUS theme
    assert any("don't copy from the preview" in c for c in texts(at.caption))


def test_export_with_no_outputs_yet(saved_project):
    saved_project.course_brief.unlink()
    at = launch(saved_project)
    assert any(i.startswith("No outputs yet.") for i in texts(at.info))


def test_metrics_summarizes_the_eval_log(saved_project):
    log = saved_project.eval_log
    metrics.append_event(log, "generation", {"content_type": "quiz", "cost_usd": 0.0123})
    metrics.append_event(
        log,
        "rollover",
        {
            "source_term": "Fall 2026",
            "target_term": "Fall 2027",
            "source_duration_weeks": 2,
            "target_duration_weeks": 2,
            "flag_count": 1,
        },
    )
    metrics.append_event(
        log, "extraction_error", {"filename": "bad.docx", "error_type": "ProtectedFileError"}
    )

    at = launch(saved_project)

    assert_no_exception(at)
    values = {m.label: m.value for m in at.metric}
    assert values["AI cost this month"] == "$0.0123"
    assert "All-time AI cost: $0.0123" in texts(at.caption)
    assert values["Rollovers"] == "1"
    assert values["Extraction errors"] == "1"
    assert "Provider in use: OpenAI gpt-4o" in texts(at.caption)
    assert "Project cost to date: $0.0123" in at.caption[-1].value


def test_metrics_compares_this_months_cost_with_last_month(saved_project):
    log = saved_project.eval_log
    with freeze_time("2026-09-15T12:00:00+00:00"):
        metrics.append_event(log, "generation", {"content_type": "quiz", "cost_usd": 0.0100})
    with freeze_time("2026-10-15T12:00:00+00:00"):
        metrics.append_event(log, "generation", {"content_type": "quiz", "cost_usd": 0.0250})
        at = launch(saved_project)

    assert_no_exception(at)
    [this_month] = [m for m in at.metric if m.label == "AI cost this month"]
    assert this_month.value == "$0.0250"
    assert this_month.delta == "+$0.0150 vs last month"
    assert "All-time AI cost: $0.0350" in texts(at.caption)
    [monthly] = [d for d in at.dataframe if "Avg cost / generation" in d.value.columns]
    assert monthly.value["Month"].tolist() == ["2026-10", "2026-09"]


def test_metrics_with_an_empty_log(saved_project):
    at = launch(saved_project)
    assert {"No content generated yet.", "No AI costs yet.", "No rollovers yet."} <= set(texts(at.caption))


def test_ferpa_notice_is_shown_where_files_are_uploaded(saved_project):
    from ui.common import FERPA_NOTICE

    at = launch(saved_project)
    assert texts(at.caption).count(FERPA_NOTICE) == 2  # Upload tab + Generate tab


def test_metrics_offers_the_evaluation_report_download(saved_project):
    at = launch(saved_project)
    assert_no_exception(at)
    assert "Download evaluation report" in [el.proto.label for el in at.get("download_button")]


def test_generate_tab_offers_a_source_material_uploader(saved_project):
    at = launch(saved_project)
    assert "Add source materials" in [e.label for e in at.expander]
    assert widget(at.button, "Add to project").disabled


def test_picker_has_no_demo_course_buttons():
    labels = [b.label for b in launch().button]
    assert not any("demo" in label.lower() for label in labels)


def test_a_saved_course_opens_on_the_review_tab(saved_project):
    at = launch(saved_project)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Review"


def test_a_project_without_a_course_opens_on_the_upload_tab(project):
    at = launch(project)
    assert at.session_state[session.ACTIVE_TAB_KEY] == "Upload"


def test_generate_defaults_the_course_level_from_the_course_number(sourced_project, llm):
    at = launch_with_source(sourced_project)
    level = widget(at.selectbox, "Course level")
    assert level.value == "upper-division"  # IS 4490

    level.set_value("graduate")
    at = click(at.run(), "Generate")

    assert "COURSE LEVEL: graduate." in llm[-1]


def test_an_assignment_can_include_an_ai_use_task(sourced_project, llm):
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("assignment")
    at = at.run()
    widget(at.text_input, "Assignment name *").input("Design Brief")
    widget(at.text_area, "What should students learn or demonstrate? *").input("Defend a design.")
    widget(at.checkbox, "Include a task where students use AI as part of their learning").check()
    at = click(at.run(), "Generate")

    assert "AI-USE COMPONENT" in llm[-1]
    # The fake draft has no AI-USE TASK section, so Chalk says so.
    assert any('no "AI-USE TASK" section' in warning for warning in texts(at.warning))


def test_an_assignment_names_its_missing_required_fields(sourced_project, llm):
    # Nov 9 UAT: mark required fields with * and say which are missing.
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("assignment")
    at = at.run()

    assert any("Assignment name; What should students learn or demonstrate?" in w for w in texts(at.warning))
    assert widget(at.button, "Generate").disabled
    assert "* Required" in texts(at.caption)

    widget(at.text_input, "Assignment name *").input("Design Brief")
    at = at.run()
    assert any(w.endswith(": What should students learn or demonstrate?.") for w in texts(at.warning))
    assert llm == []


# ---- Launch screen: your projects, and creating one that exists ---------------------------


@pytest.fixture
def projects_folder(tmp_path, monkeypatch):
    """The launch screen's courses folder, empty to start, and no courses
    left in the app's own projects/ folder."""
    folder = tmp_path / "projects"
    folder.mkdir()
    monkeypatch.setattr("ui.project_picker.DEFAULT_PARENT", folder)
    monkeypatch.setattr("ui.project_picker.LEGACY_PARENT", tmp_path / "no-legacy-projects")
    return folder


def test_your_projects_lists_and_opens_projects_in_the_projects_folder(projects_folder):
    init_project(projects_folder, "IS-4490-Fall-2027")
    init_project(projects_folder, "IS-6640-Fall-2027")
    at = launch()

    choice = widget(at.selectbox, "Your projects")
    assert sorted(choice.options) == ["IS-4490-Fall-2027", "IS-6640-Fall-2027"]
    second = choice.options[1]
    choice.select_index(1)
    at = click(at, "Open")

    assert_no_exception(at)
    assert any(f"Opened project {second}." in s.value for s in at.success)


def test_no_project_list_when_the_projects_folder_is_empty(projects_folder):
    at = launch()
    assert "Your projects" not in {s.label for s in at.selectbox}


def test_creating_a_project_that_exists_offers_to_open_it(projects_folder):
    init_project(projects_folder, "IS-6640-Fall-2027")
    at = launch()
    widget(at.text_input, "Project name").input("IS-6640-Fall-2027")

    at = click(at, "Create project")

    assert any("already a course project named IS-6640-Fall-2027" in w.value for w in at.warning)
    at = click(at, "Open IS-6640-Fall-2027")
    assert_no_exception(at)
    assert any("Opened project IS-6640-Fall-2027" in s.value for s in at.success)


def test_choosing_another_name_dismisses_the_offer(projects_folder):
    init_project(projects_folder, "IS-6640-Fall-2027")
    at = launch()
    widget(at.text_input, "Project name").input("IS-6640-Fall-2027")
    at = click(click(at, "Create project"), "Choose another name")

    assert not any("already a course project" in w.value for w in at.warning)
    assert "Open IS-6640-Fall-2027" not in {b.label for b in at.button}


# ---- A schedule with no dates -------------------------------------------------------


def test_review_asks_for_week1_of_an_undated_schedule_and_redates_it(project, tmp_path):
    import datetime as dt

    from tests.test_undated_schedule import _outline_syllabus

    pending = _pending(project, tmp_path, lambda path: _outline_syllabus(path, meetings=3), "outline.docx")
    at = launch(project, chalk_pending_extraction=pending)
    assert any("schedule has no dates" in i for i in texts(at.info))
    [week1] = at.date_input
    assert week1.value == dt.date(2026, 8, 24)  # Fall 2026's first day, from the calendar

    week1.set_value(dt.date(2026, 8, 31))
    at = click(at.run(), "Confirm and save")

    assert_no_exception(at)
    weeks = [w.date for w in load_course(project).weeks if not w.is_break]
    assert weeks == [dt.date(2026, 8, 31), dt.date(2026, 9, 7), dt.date(2026, 9, 14)]


def test_review_assumes_an_undated_class_meets_through_a_break_it_doesnt_mention(project, tmp_path):
    from tests.test_undated_schedule import _outline_syllabus

    pending = _pending(project, tmp_path, _outline_syllabus, "outline.docx")  # 10 meetings, crosses Fall Break
    at = launch(project, chalk_pending_extraction=pending)
    [no_class] = at.checkbox
    assert no_class.label == "No class during Fall Break (10/10 - 10/18)"
    assert no_class.value is False
    assert not any("Fall Break" in str(row) for row in at.dataframe[-1].value.values.tolist())

    no_class.check()
    at = click(at.run(), "Confirm and save")

    assert_no_exception(at)
    assert [w.label for w in load_course(project).weeks if w.is_break] == ["Fall Break (10/10 - 10/18)"]


def test_review_doesnt_ask_for_week1_of_a_dated_schedule(project, tmp_path):
    pending = _pending(project, tmp_path, md_builder.build_minimal_syllabus, "s.md")
    assert not launch(project, chalk_pending_extraction=pending).date_input


# ---- Sessions -----------------------------------------------------------------------


def test_rollover_into_a_later_session_sets_week1_and_the_length(saved_project):
    import datetime as dt

    from chalk.sessions import SessionSpan

    at = launch(saved_project)
    widget(at.selectbox, "Session").set_value(SessionSpan(2, 3))
    at = at.run()
    assert "Session 2 of Fall 2027 starts Monday, September 27." in texts(at.caption)
    assert widget(at.number_input, "Duration (weeks)").value == 10

    at = click(at, "Preview rollover")

    assert_no_exception(at)
    plan = at.session_state["chalk_rollover_plan"].plan
    first = next(w for w in plan.rolled_over.weeks if not w.is_break)
    assert first.date == dt.date(2027, 9, 27)
    assert plan.rolled_over.course.duration_weeks == 10


def test_an_undated_course_can_start_in_a_later_session(project, tmp_path):
    import datetime as dt

    from chalk.sessions import SessionSpan
    from tests.test_undated_schedule import _outline_syllabus

    pending = _pending(project, tmp_path, lambda path: _outline_syllabus(path, meetings=10), "outline.docx")
    at = launch(project, chalk_pending_extraction=pending)
    assert widget(at.selectbox, "Session").value == SessionSpan(1, 2)  # 10 meetings

    widget(at.selectbox, "Session").set_value(SessionSpan(2, 3))
    at = at.run()
    [week1] = at.date_input
    assert week1.value == dt.date(2026, 9, 28)  # Session 2 of Fall 2026
    assert tables_first_date(at) == "Sep 28 (9/28)"


def tables_first_date(at) -> str:
    """The Date column of the Review tab's first week row."""
    [weeks] = [frame for frame in at.dataframe if "Date" in frame.value.columns]
    return weeks.value["Date"].iloc[0]


def test_a_summer_rollover_offers_10_or_12_weeks(saved_project):
    import datetime as dt

    at = launch(saved_project)
    widget(at.selectbox, "Target term").set_value("Summer 2027")
    at = at.run()
    from chalk.sessions import summer_length

    length = widget(at.selectbox, "Summer length")
    assert length.options == ["Full summer term (12 weeks)", "10 weeks"]
    assert widget(at.number_input, "Duration (weeks)").value == 10  # the saved course has 2 weeks

    length.set_value(summer_length(12))
    at = click(at.run(), "Preview rollover")

    assert_no_exception(at)
    plan = at.session_state["chalk_rollover_plan"].plan
    assert plan.rolled_over.course.duration_weeks == 12
    assert next(w for w in plan.rolled_over.weeks if not w.is_break).date == dt.date(2027, 5, 17)


# ---- Grading Assistant -------------------------------------------------------------------


def test_grading_strictness_starts_at_standard(project):
    at = launch(project, **{session.ACTIVE_TAB_KEY: "Grading Assistant"})

    assert_no_exception(at)
    [strictness] = [e for e in at.get("button_group") if e.label == "Grading strictness"]
    assert strictness.value == "standard"
    assert list(strictness.options) == ["Lenient", "Standard", "Strict"]


def _grading_notes(at: AppTest) -> list[str]:
    return texts(at.info) + texts(at.error)


def test_grading_says_student_work_goes_to_the_hosted_provider(project):
    at = launch(project, **{session.ACTIVE_TAB_KEY: "Grading Assistant"})

    assert_no_exception(at)
    assert any("is sent to OpenAI" in note for note in _grading_notes(at))
    assert any(u.label == "Upload student submission *" for u in at.get("file_uploader"))


def test_grading_with_a_local_model_says_student_work_stays_here(tmp_project):
    tmp_project.env.write_text(
        "LLM_PROVIDER=openai\nLLM_API_KEY=ollama\nLLM_BASE_URL=http://localhost:11434/v1\nLLM_MODEL=llama3.1:70b\n",
        encoding="utf-8",
    )
    at = launch(tmp_project, **{session.ACTIVE_TAB_KEY: "Grading Assistant"})

    assert_no_exception(at)
    assert any("stays on this computer" in note for note in _grading_notes(at))


def test_grading_is_off_for_a_provider_not_approved_for_student_data(tmp_project):
    tmp_project.env.write_text(
        "LLM_PROVIDER=gemini\nLLM_API_KEY=g-test\n"
        "LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/\nLLM_MODEL=gemini-3.5-flash-lite\n",
        encoding="utf-8",
    )
    at = launch(tmp_project, **{session.ACTIVE_TAB_KEY: "Grading Assistant"})

    assert_no_exception(at)
    assert any("Google Gemini isn't approved" in note for note in texts(at.error))
    assert not any(u.label == "Upload student submission *" for u in at.get("file_uploader"))


def test_grading_asks_for_a_provider_before_any_upload(tmp_project):
    at = launch(tmp_project, **{session.ACTIVE_TAB_KEY: "Grading Assistant"})
    at = click(at, "Skip for now")

    assert_no_exception(at)
    assert any("to use the Grading Assistant" in note for note in texts(at.info))
    assert not any(u.label == "Upload student submission *" for u in at.get("file_uploader"))


def test_upload_and_grading_mark_their_required_fields(saved_project):
    # Nov 9 UAT: required fields carry a *, and the page says what's missing.
    at = launch(saved_project)
    captions = texts(at.caption)

    assert "* Required: choose your syllabus file to extract the course." in captions
    assert (
        "Fill in the required fields (marked *) to analyze: the student submission and the instructions "
        "and rubric." in captions
    )
    assert widget(at.button, "Analyze Submission").disabled


# ---- Ollama: pre-filled address and Find Ollama (Nov 9 UAT) -------------------------


def _choose_ollama(tmp_project, monkeypatch, found):
    from chalk.ollama import OllamaServer

    monkeypatch.setattr("ui.provider_form.find_ollama", lambda hosts: found and OllamaServer(*found))
    at = launch(tmp_project)
    at.radio[0].set_value("Local model (Ollama)")
    return at.run()


def test_ollama_fields_start_with_the_readme_defaults(tmp_project, monkeypatch):
    at = _choose_ollama(tmp_project, monkeypatch, None)

    assert widget(at.text_input, "Endpoint URL").value == "http://localhost:11434/v1"
    assert widget(at.text_input, "Model name").value == "llama3.1:70b"
    assert "ollama list" in widget(at.text_input, "Endpoint URL").help


def test_the_example_ollama_address_is_not_a_link():
    # Clicking the address opened a "page not found" page; in backticks it's plain code.
    from ui.provider_form import captions

    assert "`http://localhost:11434/v1`" in captions()[-1]


def test_find_ollama_fills_the_address_and_lists_the_installed_models(tmp_project, monkeypatch):
    at = _choose_ollama(tmp_project, monkeypatch, ("http://127.0.0.1:11434/v1", ("gemma3:4b", "llama3.1:8b")))

    at = click(at, "Find Ollama")

    assert_no_exception(at)
    assert widget(at.text_input, "Endpoint URL").value == "http://127.0.0.1:11434/v1"
    assert widget(at.selectbox, "Model name").options == ["gemma3:4b", "llama3.1:8b"]
    assert widget(at.selectbox, "Model name").value == "gemma3:4b"
    assert any("Found Ollama at" in s for s in texts(at.success))


def test_find_ollama_says_how_to_pull_a_model_when_none_is_installed(tmp_project, monkeypatch):
    at = click(_choose_ollama(tmp_project, monkeypatch, ("http://localhost:11434/v1", ())), "Find Ollama")

    assert any("no models are installed yet" in w and "ollama pull" in w for w in texts(at.warning))
    assert widget(at.text_input, "Model name").value == "llama3.1:70b"


def test_find_ollama_explains_how_to_find_the_address_when_it_isnt_running(tmp_project, monkeypatch):
    at = click(_choose_ollama(tmp_project, monkeypatch, None), "Find Ollama")

    assert any(w.startswith("Couldn't find Ollama on this computer.") and "ollama serve" in w for w in texts(at.warning))
    assert widget(at.text_input, "Endpoint URL").value == "http://localhost:11434/v1"


# ---- Launch screen: open vs start, and where courses are saved (Nov 9 UAT) ----------------


def test_the_launch_screen_separates_opening_a_course_from_starting_one(projects_folder):
    at = launch()

    headings = [h.value for h in at.subheader]
    assert "Open an existing course" in headings and "Start a new course" in headings
    assert "Pick up a course you've already set up in Chalk." in texts(at.caption)
    assert f"New courses are saved in `{projects_folder}`, so their files are easy to find." in texts(at.caption)


def test_courses_still_in_the_app_folder_are_listed_and_labeled(projects_folder, tmp_path, monkeypatch):
    legacy = tmp_path / "app-projects"
    monkeypatch.setattr("ui.project_picker.LEGACY_PARENT", legacy)
    init_project(projects_folder, "IS-6640-Spring-2027")
    init_project(legacy, "IS-4490-Fall-2026")

    at = launch()

    assert widget(at.selectbox, "Your projects").options == [
        "IS-6640-Spring-2027",
        "IS-4490-Fall-2026 (in the Chalk app folder)",
    ]


def test_show_the_courses_folder_opens_it(projects_folder, monkeypatch):
    opened = []
    monkeypatch.setattr("ui.project_picker.open_in_file_manager", lambda folder: opened.append(folder) or True)
    init_project(projects_folder, "IS-6640-Spring-2027")

    click(launch(), "Show the courses folder")

    assert opened == [projects_folder]


def test_show_the_courses_folder_names_it_when_it_cant_open(projects_folder, monkeypatch):
    monkeypatch.setattr("ui.project_picker.open_in_file_manager", lambda folder: False)
    init_project(projects_folder, "IS-6640-Spring-2027")

    at = click(launch(), "Show the courses folder")

    assert f"Your courses are in `{projects_folder}`." in texts(at.info)


def test_export_says_where_the_files_are_saved_and_opens_the_folder(saved_project, monkeypatch):
    opened = []
    monkeypatch.setattr("ui.export_view.open_in_file_manager", lambda folder: opened.append(folder) or True)
    at = launch(saved_project)

    assert any(f"Saved on this computer in `{saved_project.outputs_dir}`" in c for c in texts(at.caption))
    at = click(at, "Open the folder")

    assert opened == [saved_project.outputs_dir]


def test_export_names_the_folder_when_it_cant_be_opened(saved_project, monkeypatch):
    monkeypatch.setattr("ui.export_view.open_in_file_manager", lambda folder: False)

    at = click(launch(saved_project), "Open the folder")

    assert f"Open this folder in File Explorer or Finder: `{saved_project.outputs_dir}`" in texts(at.info)


# ---- Settings → More settings: the links Chalk uses (sponsor, Nov 9) ----------------------


def test_more_settings_lists_every_link_with_what_its_for(saved_project):
    at = launch(saved_project)

    calendar = widget(at.text_input, "University of Utah academic calendars")
    assert calendar.value == "https://registrar.utah.edu/academic-calendars/"
    assert "calendars.json" in calendar.help
    assert widget(at.button, "Put every link back").disabled


def test_more_settings_leaves_out_the_ai_providers_pages(saved_project):
    # Nov 10 UAT: not linked at all, so nothing to keep current.
    from ui.provider_form import captions

    assert not any("](" in caption for caption in captions())
    labels = [box.label for box in launch(saved_project).text_input]

    for name in ("OpenAI API keys", "Anthropic API keys", "Google AI Studio API keys", "Ollama download"):
        assert name not in labels
    assert "Canvas student guides" in labels


def test_a_changed_link_is_saved_and_used(saved_project, courses_folder):
    from chalk.links import url_for

    at = launch(saved_project)
    widget(at.text_input, "University of Utah class schedule").input("https://class-schedule.example.edu/")
    at = click(at, "Save links")

    assert_no_exception(at)
    assert "Saved. 1 link(s) differ from Chalk's own." in texts(at.success)
    assert url_for("class_schedule") == "https://class-schedule.example.edu/"
    assert (courses_folder / "Chalk links.json").is_file()
    assert widget(at.text_input, "University of Utah class schedule (changed on this computer)")

    at = click(at, "Put every link back")
    assert url_for("class_schedule") == "https://class-schedule.app.utah.edu/"


def test_a_bad_link_is_refused(saved_project, courses_folder):
    at = launch(saved_project)
    widget(at.text_input, "Canvas student guides").input("community.canvaslms.com")
    at = click(at, "Save links")

    assert any("isn't a web address" in e for e in texts(at.error))
    assert not (courses_folder / "Chalk links.json").exists()


def test_the_main_framework_is_chosen_in_more_settings(saved_project):
    from chalk.generation.educational_frameworks import load_main_framework

    at = launch(saved_project)
    assert widget(at.selectbox, "Main framework for assignments").value == "backward_design"  # the default
    widget(at.selectbox, "Main framework for assignments").set_value("fink")
    at = at.run()

    assert_no_exception(at)
    assert "Saved. Assignments now use Fink's Taxonomy of Significant Learning." in texts(at.success)
    assert load_main_framework() == "fink"


def test_the_generate_form_has_no_framework_dropdown(sourced_project):
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("assignment")
    at = at.run()

    assert "Educational framework (optional)" not in [box.label for box in at.selectbox]
    assert any("Backward Design (UbD)" in caption for caption in texts(at.caption))  # the default


def test_no_framework_hides_the_evidence_box(sourced_project):
    from chalk.generation.educational_frameworks import save_main_framework

    save_main_framework("none")
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("assignment")
    at = at.run()

    assert "Evidence of learning (optional)" not in [box.label for box in at.text_area]


def test_an_assignment_uses_the_main_framework(sourced_project, llm):
    from chalk.generation.educational_frameworks import save_main_framework

    save_main_framework("constructive_alignment")
    at = launch_with_source(sourced_project)
    widget(at.selectbox, "Content type").set_value("assignment")
    at = at.run()
    assert any("Constructive Alignment" in caption for caption in texts(at.caption))
    widget(at.text_input, "Assignment name *").input("Design Brief")
    widget(at.text_area, "What should students learn or demonstrate? *").input("Defend a design.")
    widget(at.text_area, "Evidence of learning (optional)").input("A defended design memo")
    at = click(at.run(), "Generate")

    assert_no_exception(at)
    assert "Use Constructive Alignment" in llm[-1]
    assert "A defended design memo" in llm[-1]


# ---- Rollover: the new term's class time and place (Nov 9 UAT) --------------------------


def test_rollover_asks_for_the_new_class_time_and_location(saved_project):
    at = launch(saved_project)

    class_time = widget(at.text_input, "New class days and time")
    location = widget(at.text_input, "New location")
    assert class_time.value == load_course(saved_project).course.meeting_pattern
    assert location.value == ""
    assert "becomes TBA" in location.help
    assert any("[class schedule](https://class-schedule.app.utah.edu/)" in c for c in texts(at.caption))


def test_picking_new_class_days_fills_them_into_the_class_time(saved_project):
    # Dec 9 UAT: Dave picked Wednesday; the class time should follow, leaving only the time to check.
    course_data = load_course(saved_project)
    save_course(
        saved_project,
        course_data.model_copy(update={"course": course_data.course.model_copy(update={"meeting_pattern": "Thursday 6:00 - 10:00 pm"})}),
    )
    at = launch(saved_project)

    widget(at.multiselect, "Class meets on").set_value(["Wed"])
    at = at.run()

    assert_no_exception(at)
    assert widget(at.text_input, "New class days and time").value == "Wednesday 6:00 - 10:00 pm"


def test_rollover_has_no_option_for_moving_weeks_past_a_break(saved_project):
    # Nov 10 UAT: it always happens, so there's nothing to tick.
    at = launch(saved_project)

    assert not any("past a break" in box.label for box in at.checkbox)
    at = click(at, "Preview rollover")
    assert_no_exception(at)


def test_each_build_tab_says_where_it_sits_in_the_workflow(saved_project):
    # Nov 9 UAT: make the path through Chalk obvious.
    captions = texts(launch(saved_project).caption)

    for step in ("Step 1 of 4 · Upload.", "Step 2 of 4 · Review.", "Step 3 of 4 · Rollover.", "Step 4 of 4 · Export."):
        assert any(step in caption for caption in captions), step
    assert any("Optional · Generate." in caption for caption in captions)


def test_a_rollover_preview_keeps_what_was_typed_while_it_computes(saved_project, monkeypatch):
    # Nov 10 UAT: with a new location typed, Preview rollover "didn't do
    # anything" until the third click. The fields were hidden while the
    # preview computed, so Streamlit forgot them, and the finished preview
    # no longer matched the inputs.
    pending = []

    def run_later(fn, *args, **kwargs) -> Future:
        future: Future = Future()
        pending.append((future, fn, args, kwargs))
        return future

    monkeypatch.setattr("ui.background._submit", run_later)
    at = launch(saved_project)
    widget(at.text_input, "New location").input("WEB L104")
    widget(at.number_input, "Duration (weeks)").set_value(load_course(saved_project).course.duration_weeks)
    at = click(at, "Preview rollover")  # still computing on this run

    future, fn, args, kwargs = pending.pop()
    future.set_result(fn(*args, **kwargs))
    at = at.run()

    assert_no_exception(at)
    assert widget(at.text_input, "New location").value == "WEB L104"
    assert any(s.startswith("Rollover preview") for s in texts(at.subheader))
