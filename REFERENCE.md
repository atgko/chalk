# Chalk technical reference

This is the technical companion to the [README](README.md), which is written for instructors. It covers running Chalk from the source code, the command line, configuration files, the academic calendar, prompt templates, and changing the code. For the yearly upkeep (calendar, prices, Python, building a new download), see [MAINTAINING.md](MAINTAINING.md).

## Contents

1. [Running from the source code](#1-running-from-the-source-code)
2. [Command-line reference](#2-command-line-reference)
3. [Updating the academic calendar](#3-updating-the-academic-calendar)
4. [Configuring an AI provider by hand](#4-configuring-an-ai-provider-by-hand)
5. [Customizing prompt templates](#5-customizing-prompt-templates)
6. [Forking and customizing the repo](#6-forking-and-customizing-the-repo)

---

## 1. Running from the source code

Instructors should use a release download (see the README), which carries its own Python. Running from the source code needs **Python 3.11 or newer** (check with `python --version`; get it from [python.org](https://www.python.org/downloads/), and on Windows tick "Add python.exe to PATH").

Download the code from GitHub (**Code → Download ZIP**, then unzip it), or clone it:

```bash
git clone https://github.com/atgko/chalk.git
```

Then double-click `Start Chalk.bat` (Windows) or `Start Chalk.command` (macOS; on Linux, run `./"Start Chalk.command"`). The first start creates a `.venv` and downloads Chalk's components, which takes a couple of minutes and needs internet; after that it opens in seconds. [GETTING-STARTED.md](GETTING-STARTED.md) walks through this step by step, including the sample course.

**Manual setup.** The launchers do this for you. To set up by hand instead (for development, say):

```bash
python -m venv .venv
.venv\Scripts\activate         # Windows
source .venv/bin/activate      # macOS / Linux
pip install -r requirements.txt
streamlit run app.py                                  # launch screen
streamlit run app.py -- --project "path/to/project"   # open a project directly
```

**Sample course.** `python toolkit.py demo` puts a sample course, with a synthetic syllabus already loaded, in Documents/Chalk Courses, so it shows on the launch screen. `--reset` puts it back to its original state. [DEMO.md](DEMO.md) is a guided walkthrough of it.

**Where courses are saved.** Projects go in a **Chalk Courses** folder in the user's Documents folder. Set `CHALK_PROJECTS_DIR` to use another one. Projects made before Nov 2026 in the `projects/` folder next to the launchers are still listed.

## 2. Command-line reference

Everything the app does is also available from a terminal, which is useful for scripting or working without a browser. Run commands from the repo folder with the virtual environment active. Every command except `init` takes `--project <folder>` (default: the current folder).

```bash
python toolkit.py init --name "IS-6640-Fall-2027" [--dir <parent folder>]
python toolkit.py extract path/to/syllabus.docx --project IS-6640-Fall-2027 [--continue-anyway]
python toolkit.py extract path/to/syllabus.pdf --project IS-6640-Fall-2027 [--read-pdf-with local|ai]
python toolkit.py rollover --term "Fall 2027" --project IS-6640-Fall-2027 [--session 2-3] [--weeks 12] [--week1-date 2027-08-23] [--meeting-days TR] [--no-break "Fall Break"] [--no-llm] [--yes]
python toolkit.py export --project IS-6640-Fall-2027
python toolkit.py add path/to/chapter-3-summary.pdf --project IS-6640-Fall-2027
python toolkit.py generate quiz --week 3 --source chapter-3-summary.pdf --project IS-6640-Fall-2027 [--count 5] [--format mixed]
python toolkit.py generate quiz --week 3 --source notes.md --multiple-choice 4 --short-answer 2   # a mixed quiz with a set split
python toolkit.py generate discussion --week 3 --source notes.md [--count 3] [--level graduate]   # level defaults from the course number
python toolkit.py generate assignment --assignment "Design Brief" --assignment-goal "Defend a design." --source notes.md [--ai-component]
python toolkit.py generate summary --week 3 --source notes.md
python toolkit.py generate slides --week 3 --source notes.md [--notes "bullet points or an excerpt"]
python toolkit.py generate rubric --assignment "Lab 3" --description-file lab3.docx --source notes.md [--points 100]
python toolkit.py report --project IS-6640-Fall-2027
python toolkit.py demo [--reset]
python toolkit.py status --project IS-6640-Fall-2027
```

- `extract` asks before saving past a failed term/Week-1 check. `--continue-anyway` skips the question, and the override is still logged. A PDF is read on this computer unless you pass `--read-pdf-with ai`.
- `rollover` prints the full preview and asks before writing. `--yes` skips the question. If the term isn't in the calendar, it asks for the first day of classes (or pass `--week1-date`). `--session` (`1`, `2`, `3`, `1-2`, `2-3`, or `1-3`) rolls into those 5-week sessions: it sets Week 1 to the session's first day and, unless you pass `--weeks`, the length to 5 or 10 weeks. `--week1-date` overrides it. Summer terms have no sessions; use `--weeks 10` or `--weeks 12`. `--meeting-days` (e.g. `TR`, `MW`, `"Mon,Wed"`) limits holiday warnings to class days; `--no-break` (repeatable) drops a break the class meets through.
- `generate` shows the estimated cost, asks before replacing an existing draft (`--yes` skips this), then saves the draft and prints tokens used and cost. It needs at least one `--source` file of your own besides the syllabus; `--source` can be repeated.
- `report` writes `outputs/evaluation-report.md`.
- Run `python toolkit.py <command> -h` for every option.

The CLI uses the AI provider saved in the app (Settings → AI Provider), one for every course. A project's own `.env` overrides it (section 4), and so does any `LLM_*` variable already set in your shell.

## 3. Updating the academic calendar

Calendar data lives in `data/calendars.json` inside each project. The toolkit's master copy is `resources/data/calendars.json`, which new projects copy from. It covers University of Utah terms through the 2029–2030 academic year. To add a term, open the file in any text editor, copy the last term block, paste it after (mind the comma between blocks), and update the values from [registrar.utah.edu/academic-calendars](https://registrar.utah.edu/academic-calendars/):

```json
{
  "term": "Fall 2030",
  "start": "2030-08-26",
  "end": "2030-12-12",
  "verified_against": "https://registrar.utah.edu/academic-calendars/",
  "verified_date": "2029-06-01",
  "no_class_dates": [
    { "label": "Labor Day", "date": "2030-09-02" },
    { "label": "Fall Break", "date_start": "2030-10-12", "date_end": "2030-10-20" }
  ]
}
```

(Dates above are illustrative.) Single-day holidays use `date`, and multi-day breaks use `date_start` and `date_end`. Break labels should match how syllabi name them (e.g. "Fall Break") so rollover can move those rows. When rolling into a different season (e.g. Fall → Spring), the syllabus's break rows are replaced with the target term's own breaks that fall within the course, and the preview says what was removed and added. No code changes are needed. For a term that isn't in the file, rollover asks for the first day of classes instead.

An existing course keeps its own copy of the calendar. If an instructor's course is missing a new term, they can copy `calendars.json` from the new download into the course's `data` folder.

## 4. Configuring an AI provider by hand

The app's first-run screen and Settings → AI Provider save these values once for every course, in this computer's password store. To give one course different settings by hand, put all four in that project's `.env` file (start from `.env.example`); a complete `.env` overrides the saved provider for that course.

**OpenAI** (key from platform.openai.com → API keys; separate from a ChatGPT login):

```
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o
```

**Anthropic Claude** (key from console.anthropic.com → API keys; not licensed institution-wide at the University of Utah, so faculty use a personal key and pay their own usage):

```
LLM_PROVIDER=anthropic
LLM_API_KEY=sk-ant-...
LLM_BASE_URL=           (leave blank)
LLM_MODEL=claude-sonnet-5
```

**Ollama** (a model on the instructor's computer or a university server; Ollama is OpenAI-compatible):

```
LLM_PROVIDER=openai
LLM_API_KEY=ollama
LLM_BASE_URL=http://localhost:11434/v1     (or http://your-vm-ip:11434/v1)
LLM_MODEL=llama3.2:3b                      (any model shown by `ollama list`)
```

The app's Ollama fields start at `http://localhost:11434/v1` and `llama3.1:70b`; **Find Ollama** checks the typed address, `OLLAMA_HOST`, then localhost, and lists the models pulled there. A small model such as `llama3.2:3b` runs on an ordinary laptop but writes noticeably weaker drafts than GPT-4o or Claude. A 70B model on a server with an NVIDIA GPU (24 GB+ VRAM) is competitive for structured tasks like quizzes and rubrics. `cost_rates.local.default` in `config.json` is `0.0`.

**Google Gemini** (key from aistudio.google.com → Get API key; not sanctioned by the University of Utah, so course materials only, never student work):

```
LLM_PROVIDER=gemini
LLM_API_KEY=AIza...
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-3.5-flash-lite
```

**Cost rates.** Costs are calculated from the per-1,000-token rates in each project's `config.json` under `cost_rates` (the master copy is `resources/config.json`). When a provider changes its prices, edit the numbers there. The app's model dropdown lists exactly the models that have a rate. A model set by hand with no rate shows its cost as "unknown" rather than $0.

**Error detail.** Before giving a download to faculty, set `_SHOW_PROVIDER_DETAILS` in `chalk/llm_client.py` to `False`, so errors show only Chalk's plain-English message and not the provider's raw text.

## 5. Customizing prompt templates

Each project has a `prompts/` folder with one plain-text template per content type: `quiz.txt`, `discussion.txt`, `assignment.txt`, `rubric.txt`, `summary.txt`, `slides.txt`. Edit them in any text editor to change tone, structure, or emphasis. No Python is involved. The defaults new projects copy are in `resources/prompts/`; if a project's template file is deleted, the default is used.

Words in `{curly braces}` are filled in automatically. Each template must keep its required placeholders. If one is removed, Chalk refuses to generate and names the missing placeholder and the file.

| Template | Required placeholders |
|---|---|
| all | `{course_title}`, `{learning_objectives}`, `{source_material_context}` |
| quiz | `{week_number}`, `{topics}`, `{question_count}`, `{format}` |
| discussion | `{week_number}`, `{topics}`, `{prompt_count}` |
| rubric | `{assignment_name}`, `{assignment_description}`, `{total_points}` |
| summary | `{week_number}`, `{topics}` |
| slides | `{week_number}`, `{topics}`, `{slide_notes}` |

Two placeholders are optional: `{course_level_guidance}` (every template) and `{ai_component_guidance}` (the assignment template) mark where the course-level and AI-use instructions go. Templates from before they existed still work: Chalk adds those instructions at the end of the prompt instead.

Other braces, such as Pandoc's `{.columns}`, are left alone.

**Slides** follow the IS 4490 pptx pipeline conventions (a YAML title block, `##` slide titles with `<!-- Slide N -->` comments, no `#` headings) and can be fed straight into `scripts/convert-slides-to-pptx.sh`.

## 6. Forking and customizing the repo

### 6a. How to fork on GitHub

Click **Fork** on the repository page to get your own copy, then clone it as in section 1. Pull upstream changes with `git remote add upstream https://github.com/atgko/chalk.git` and `git pull upstream master`.

### 6b. Changing the institution or calendar data

- Replace `resources/data/calendars.json` with your institution's terms (same shape as section 3), and update `institution` and `calendar_source` in `resources/config.json`. New projects pick these up. Existing projects keep their own copies.
- Renaming the tool: change `PROJECT_NAME` in `chalk/branding.py`. The app title, CLI help, and Canvas HTML comment all use it. Update the README's heading by hand.

### 6c. Adding a new output type

1. Add a `ContentSpec` to `chalk/generation/specs.py` (key, label, output folder, required placeholders, max tokens).
2. Add `resources/prompts/<key>.txt` containing those placeholders.
3. If it needs inputs beyond a week number, add them to `GenerationRequest` and `_type_variables` in `chalk/generation/engine.py`, the Generate tab (`ui/generate_view.py`), and the `generate` command (`chalk/cli.py`).

### 6d. Developing

Install dev tools with `pip install -r requirements-dev.txt` and run `pytest`. The suite (including Streamlit UI tests) enforces 80% coverage. All logic lives in the `chalk` package; `ui/` and `chalk/cli.py` are thin layers over `chalk/pipeline.py` and `chalk/generation/`. See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch and pull-request routine, `DECISIONS.md` for design decisions, and `PLAN.md` for the original build plan.

### 6e. The instructor guide

`docs/chalk-instructor-guide.pdf` is the step-by-step guide for instructors. `bundle/build_bundle.py` copies it to the top of every release download as **Chalk Instructor Guide.pdf**, next to Start Chalk, and the README links to it. Its source is `docs/chalk-instructor-guide.docx` (not shipped). To update it, edit the Word file, then **File → Save As → PDF** over `docs/chalk-instructor-guide.pdf` (same name), commit both, and build a new download. Keep the guide in step with the app: it describes the tabs and buttons by name.
