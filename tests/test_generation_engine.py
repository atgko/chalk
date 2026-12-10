"""Tests for chalk.generation.engine (F-05a-e) with a mocked LLM: prompt
assembly, the AI-draft banner, output paths, cost + metrics logging,
save-with-archive, and the overwrite warning."""

import datetime as dt
from pathlib import Path

import pytest

from chalk import metrics
from chalk.errors import GenerationError, LLMProviderError
from chalk.generation.engine import (
    SYSTEM_PROMPT,
    GenerationRequest,
    build_prompt,
    estimate_cost,
    expected_output_tokens,
    generate,
    output_path_for,
    overwrite_warning,
    save_draft,
    spec_for,
)
from tests.sample_course import build_sample_course_data

TODAY = dt.date(2026, 9, 24)
NOTES = ("notes.txt",)


@pytest.fixture(autouse=True)
def notes(tmp_project):
    """The instructor source file that generate() requires."""
    (tmp_project.source_dir / NOTES[0]).write_text("Subnetting notes", encoding="utf-8")


@pytest.fixture
def llm(monkeypatch):
    """Mocked chalk.generation.engine.complete; `llm.reply` sets the text,
    `llm.calls` records (prompt, system, max_tokens)."""

    class _Llm:
        reply = "## Questions\nQ1. What is a subnet?\n\n## Answer Key\nA1. A network slice."
        def __init__(self):
            self.calls: list = []

        def __call__(self, prompt, system="", max_tokens=2000, on_text=None):
            self.calls.append((prompt, system, max_tokens))
            if on_text is not None:
                on_text(len(self.reply))
            return {"text": self.reply, "input_tokens": 1200, "output_tokens": 400}

    fake = _Llm()
    monkeypatch.setattr("chalk.generation.engine.complete", fake)
    for key, value in {"LLM_PROVIDER": "openai", "LLM_API_KEY": "sk", "LLM_MODEL": "gpt-4o"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    return fake


@pytest.fixture
def course():
    return build_sample_course_data()


# ---- Prompt assembly ----------------------------------------------------------------------


def test_quiz_prompt_carries_week_topics_objectives_and_options(tmp_project, course):
    prompt = build_prompt(
        tmp_project, course, GenerationRequest("quiz", week_number=3, question_count=7, quiz_format="short answer")
    )
    assert "IS 6640 Networking and Servers" in prompt
    assert "Week 3 covers: Topic 3A; Topic 3B" in prompt
    assert "- Configure and secure Linux servers" in prompt
    assert "Generate 7 questions in short answer format." in prompt
    assert "No source materials were provided" in prompt
    assert "{" not in prompt


def test_mixed_quiz_prompt_states_the_split(tmp_project, course):
    prompt = build_prompt(
        tmp_project,
        course,
        GenerationRequest(
            "quiz", week_number=3, question_count=5, multiple_choice_count=3, short_answer_count=2
        ),
    )
    assert "Generate 5 questions in mixed (exactly 3 multiple choice and 2 short answer) format." in prompt


def test_mixed_quiz_without_a_split_leaves_it_to_the_model(tmp_project, course):
    prompt = build_prompt(tmp_project, course, GenerationRequest("quiz", week_number=3, question_count=5))
    assert "Generate 5 questions in mixed format." in prompt


def test_split_is_ignored_for_a_single_format_quiz(tmp_project, course):
    prompt = build_prompt(
        tmp_project,
        course,
        GenerationRequest(
            "quiz", week_number=3, question_count=4, quiz_format="multiple choice",
            multiple_choice_count=1, short_answer_count=1,
        ),
    )
    assert "Generate 4 questions in multiple choice format." in prompt


def test_prompt_includes_selected_source_material(tmp_project, course):
    (tmp_project.source_dir / "ch3.txt").write_text("CIDR notation explained", encoding="utf-8")
    prompt = build_prompt(tmp_project, course, GenerationRequest("summary", week_number=3, source_files=("ch3.txt",)))
    assert "CIDR notation explained" in prompt


def test_course_without_objectives_says_so(tmp_project, course):
    prompt = build_prompt(
        tmp_project, course.model_copy(update={"learning_objectives": []}), GenerationRequest("summary", week_number=1)
    )
    assert "(none listed in the syllabus)" in prompt


def test_week_without_topics_says_so(tmp_project, course):
    weeks = [w.model_copy(update={"topics": []}) if w.week_number == 2 else w for w in course.weeks]
    prompt = build_prompt(tmp_project, course.model_copy(update={"weeks": weeks}), GenerationRequest("summary", week_number=2))
    assert "(no topics listed for this week)" in prompt


def test_discussion_prompt_asks_for_leveled_prompts(tmp_project, course):
    prompt = build_prompt(tmp_project, course, GenerationRequest("discussion", week_number=2, prompt_count=4))
    assert "Write 4 discussion prompts" in prompt
    for level in ("Recall", "Application", "Analysis"):
        assert level in prompt


def test_rubric_prompt_forbids_grading(tmp_project, course):
    prompt = build_prompt(
        tmp_project,
        course,
        GenerationRequest("rubric", assignment_name="Lab 3", assignment_description="Build a VLAN", total_points=50),
    )
    assert "Assignment: Lab 3" in prompt and "Build a VLAN" in prompt and "worth 50 points" in prompt
    assert "Do not grade, score, or evaluate any student work" in prompt
    assert "Never grade, score, or evaluate student work." in SYSTEM_PROMPT


def test_slides_prompt_uses_notes_or_a_fallback(tmp_project, course):
    with_notes = build_prompt(tmp_project, course, GenerationRequest("slides", week_number=1, slide_notes="OSI layers"))
    without = build_prompt(tmp_project, course, GenerationRequest("slides", week_number=1))
    assert "OSI layers" in with_notes
    assert "(none — use the week's topics)" in without
    assert ":::: {.columns}" in without


@pytest.mark.parametrize(
    ("request_", "message"),
    [
        (GenerationRequest("quiz", week_number=42), "Week 42 isn't in this course's schedule"),
        (GenerationRequest("quiz", week_number=1, question_count=0), "Question count must be at least 1"),
        (GenerationRequest("quiz", week_number=1, quiz_format="essay"), "Quiz format must be one of"),
        (
            GenerationRequest("quiz", week_number=1, question_count=5, multiple_choice_count=3, short_answer_count=3),
            "3 multiple choice and 3 short answer make 6 questions, not 5",
        ),
        (
            GenerationRequest("quiz", week_number=1, question_count=5, multiple_choice_count=5, short_answer_count=0),
            "A mixed quiz needs at least one multiple-choice and one short-answer question",
        ),
        (
            GenerationRequest("quiz", week_number=1, question_count=5, multiple_choice_count=5),
            "Give both the multiple-choice and the short-answer count",
        ),
        (GenerationRequest("discussion", week_number=1, prompt_count=0), "Prompt count must be at least 1"),
        (GenerationRequest("rubric", assignment_name="Lab"), "needs an assignment name and a description"),
        (
            GenerationRequest("rubric", assignment_name="Lab", assignment_description="x", total_points=0),
            "Total points must be at least 1",
        ),
        (GenerationRequest("poem", week_number=1), "Unknown content type 'poem'"),
    ],
)
def test_invalid_requests_are_plain_errors(tmp_project, course, request_, message):
    with pytest.raises(GenerationError, match=message):
        build_prompt(tmp_project, course, request_)


# ---- Output paths / overwrite -------------------------------------------------------------


@pytest.mark.parametrize(
    ("request_", "relative"),
    [
        (GenerationRequest("quiz", week_number=3), "drafts/quizzes/week-3-quiz.md"),
        (GenerationRequest("discussion", week_number=3), "drafts/discussions/week-3-discussion.md"),
        (GenerationRequest("summary", week_number=3), "drafts/summaries/week-3-summary.md"),
        (GenerationRequest("slides", week_number=3), "drafts/slides/week-3-slides.md"),
        (GenerationRequest("rubric", assignment_name="Lab 3: VLANs & Trunks!"), "drafts/rubrics/lab-3-vlans-trunks-rubric.md"),
        (GenerationRequest("rubric", assignment_name="???"), "drafts/rubrics/assignment-rubric.md"),
    ],
)
def test_output_paths_follow_the_prd(tmp_project, request_, relative):
    # The Markdown working copy; the instructor's copy goes in outputs/ on Save.
    output_path_for(tmp_project, request_).parent.mkdir(parents=True, exist_ok=True)
    assert output_path_for(tmp_project, request_) == tmp_project.root / relative


def test_overwrite_warning_uses_the_prd_wording(tmp_project):
    request_ = GenerationRequest("quiz", week_number=3)
    assert overwrite_warning(tmp_project, request_) is None

    _write(output_path_for(tmp_project, request_), "old")

    assert overwrite_warning(tmp_project, request_) == (
        "A quiz already exists for Week 3. Generating a new one will archive the old version. Continue?"
    )


def test_overwrite_warning_for_a_rubric_names_the_assignment(tmp_project):
    request_ = GenerationRequest("rubric", assignment_name="Lab 3")
    _write(output_path_for(tmp_project, request_), "old")
    assert overwrite_warning(tmp_project, request_).startswith("A rubric already exists for “Lab 3”.")


# ---- Generate / save ----------------------------------------------------------------------


def test_generate_returns_a_bannered_draft_without_writing_it(tmp_project, course, llm):
    draft = generate(tmp_project, course, GenerationRequest("quiz", week_number=3, source_files=NOTES), today=TODAY)

    assert draft.text.startswith(
        "> **AI-generated draft** — review and edit before use. Generated 2026-09-24 using gpt-4o.\n\n## Questions"
    )
    assert draft.output_path == tmp_project.drafts_dir / "quizzes" / "week-3-quiz.md"
    assert not draft.output_path.exists()
    _prompt, system, max_tokens = llm.calls[0]
    assert system == SYSTEM_PROMPT
    assert max_tokens == spec_for("quiz").max_tokens


def test_generate_logs_tokens_and_cost_but_never_content(tmp_project, course, llm):
    draft = generate(tmp_project, course, GenerationRequest("quiz", week_number=3, source_files=NOTES), today=TODAY)

    event = metrics.read_events_by_type(tmp_project.eval_log, "generation")[-1]
    assert event["content_type"] == "quiz"
    assert event["week_number"] == 3
    assert event["output_file"] == "drafts/quizzes/week-3-quiz.md"
    assert (event["input_tokens"], event["output_tokens"]) == (1200, 400)
    assert event["cost_usd"] == pytest.approx(1.2 * 0.0025 + 0.4 * 0.010)
    assert draft.cost_usd == event["cost_usd"]
    assert "subnet" not in tmp_project.eval_log.read_text(encoding="utf-8")


def test_generate_with_an_unpriced_model_logs_unknown_cost(tmp_project, course, llm, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gpt-unlisted")
    draft = generate(tmp_project, course, GenerationRequest("summary", week_number=1, source_files=NOTES), today=TODAY)
    assert draft.cost_usd is None
    assert metrics.read_events_by_type(tmp_project.eval_log, "generation")[-1]["cost_usd"] is None


def test_rubric_events_have_no_week_number(tmp_project, course, llm):
    generate(tmp_project, course, GenerationRequest("rubric", assignment_name="Lab", assignment_description="x", source_files=NOTES))
    assert metrics.read_events_by_type(tmp_project.eval_log, "generation")[-1]["week_number"] is None


def test_generate_strips_a_wrapping_code_fence(tmp_project, course, llm):
    llm.reply = "```markdown\n## Key concepts\n- one\n```"
    draft = generate(tmp_project, course, GenerationRequest("summary", week_number=1, source_files=NOTES), today=TODAY)
    assert "```" not in draft.text
    assert draft.text.endswith("## Key concepts\n- one\n")


def test_generated_slides_follow_the_pipeline_conventions(tmp_project, course, llm):
    llm.reply = "# Networking\n- intro\n## Layers\n- OSI"
    draft = generate(tmp_project, course, GenerationRequest("slides", week_number=1, source_files=NOTES), today=TODAY)

    assert draft.text.startswith('---\ntitle: "Week 1: Topic 1A; Topic 1B"\nauthor: "Dave Norwood"\n---\n')
    assert "<!-- AI-generated draft — review and edit before use. Generated 2026-09-24 using gpt-4o. -->" in draft.text
    assert "<!-- Slide 2 -->\n## Layers" in draft.text
    assert "\n# " not in draft.text


def test_llm_failure_propagates_and_logs_nothing(tmp_project, course, monkeypatch):
    def _down(prompt, system="", max_tokens=2000, on_text=None):
        raise LLMProviderError("Could not reach the LLM provider.")

    monkeypatch.setattr("chalk.generation.engine.complete", _down)
    with pytest.raises(LLMProviderError):
        generate(tmp_project, course, GenerationRequest("quiz", week_number=1, source_files=NOTES))
    assert metrics.read_events_by_type(tmp_project.eval_log, "generation") == []


def test_save_draft_writes_and_archives_the_previous_version(tmp_project, course, llm):
    request_ = GenerationRequest("quiz", week_number=3, source_files=NOTES)
    first = generate(tmp_project, course, request_, today=TODAY)
    save_draft(tmp_project, first)
    llm.reply = "## Questions\nQ1. Second version"
    second = generate(tmp_project, course, request_, today=TODAY)

    path = save_draft(tmp_project, second)

    # The instructor's copy is Word, in outputs/; the Markdown is Chalk's, in drafts/ (Dec 9 UAT).
    assert path == tmp_project.outputs_dir / "quizzes" / "week-3-quiz.docx"
    assert "Second version" in _docx_text(path)
    assert "AI-generated draft" not in _docx_text(path)  # student-facing
    assert "Second version" in second.output_path.read_text(encoding="utf-8")
    archived = list((second.output_path.parent / ".archive").iterdir())
    assert len(archived) == 1 and "What is a subnet?" in archived[0].read_text(encoding="utf-8")
    assert len(list((path.parent / ".archive").iterdir())) == 1
    assert not list(tmp_project.outputs_dir.rglob("*.md"))
    assert metrics.read_events_by_type(tmp_project.eval_log, "archive")


def test_save_draft_in_the_format_the_instructor_picked(tmp_project, course, llm):
    draft = generate(tmp_project, course, GenerationRequest("quiz", week_number=3, source_files=NOTES), today=TODAY)

    assert save_draft(tmp_project, draft, "PDF (.pdf)").read_bytes().startswith(b"%PDF")
    markdown = save_draft(tmp_project, draft, "Markdown (.md)")
    assert markdown == tmp_project.outputs_dir / "quizzes" / "week-3-quiz.md"


def test_slides_are_saved_as_markdown_whatever_the_format(tmp_project, course, llm):
    draft = generate(tmp_project, course, GenerationRequest("slides", week_number=1, source_files=NOTES), today=TODAY)

    path = save_draft(tmp_project, draft, "Word (.docx)")

    assert path == tmp_project.outputs_dir / "slides" / "week-1-slides.md"
    assert path.read_text(encoding="utf-8") == draft.text


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _docx_text(path):
    from docx import Document

    return "\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)


def test_unknown_model_name_in_the_banner_when_env_is_missing(tmp_project, course, llm, monkeypatch):
    monkeypatch.delenv("LLM_MODEL")
    draft = generate(tmp_project, course, GenerationRequest("summary", week_number=1, source_files=NOTES), today=TODAY)
    assert "using unknown model." in draft.text


# ---- Estimate ------------------------------------------------------------------------------


def test_estimate_is_an_upper_bound_from_prompt_length_and_max_tokens(tmp_project, course, llm):
    request_ = GenerationRequest("quiz", week_number=3, source_files=NOTES)
    prompt_tokens = len(SYSTEM_PROMPT + build_prompt(tmp_project, course, request_)) // 4
    expected = prompt_tokens / 1000 * 0.0025 + 2000 / 1000 * 0.010
    assert estimate_cost(tmp_project, course, request_) == pytest.approx(expected)
    assert llm.calls == []  # estimating never calls the LLM


# ---- Progress ----------------------------------------------------------------------------


def test_generate_reports_its_steps_then_the_reply_streaming_in(tmp_project, course, llm):
    reports = []
    request = GenerationRequest("quiz", week_number=3, source_files=NOTES)
    expected_chars = expected_output_tokens(tmp_project, spec_for("quiz")) * 4  # before this one is logged

    generate(tmp_project, course, request, today=TODAY, on_progress=lambda f, s: reports.append((f, s)))

    steps = [step for _, step in reports]
    assert steps[:2] == ["Preparing the prompt and source materials", "Waiting for the AI to start writing"]
    fraction, step = reports[-1]
    assert step == "The AI is writing"
    assert fraction == pytest.approx(len(llm.reply) / expected_chars)


def test_expected_reply_length_comes_from_this_projects_past_generations(tmp_project, course, llm):
    spec = spec_for("quiz")
    assert expected_output_tokens(tmp_project, spec) == spec.max_tokens // 2  # no history yet

    generate(tmp_project, course, GenerationRequest("quiz", week_number=3, source_files=NOTES), today=TODAY)

    assert expected_output_tokens(tmp_project, spec) == 400  # the fake reply's output tokens


# ---- Source materials required ---------------------------------------------------------


def test_generate_needs_an_instructor_source_file(tmp_project, course, llm):
    with pytest.raises(GenerationError, match="Choose at least one of your own source materials"):
        generate(tmp_project, course, GenerationRequest("quiz", week_number=3))
    assert llm.calls == []
    assert metrics.read_events_by_type(tmp_project.eval_log, "generation") == []


def test_the_syllabus_alone_is_not_a_source(tmp_project, course, llm):
    syllabus = Path(course.course.source_file).name
    (tmp_project.source_dir / syllabus).write_text("syllabus", encoding="utf-8")

    with pytest.raises(GenerationError, match="The syllabus alone isn't enough"):
        generate(tmp_project, course, GenerationRequest("quiz", week_number=3, source_files=(syllabus,)))
    assert llm.calls == []
