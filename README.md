# Chalk

Chalk keeps your course syllabus current from term to term and helps you draft course materials from it. Upload your Word, markdown, or PDF syllabus, and Chalk reads the schedule, rolls every date forward to a new term (flagging anything you should check), and produces a Canvas-ready syllabus page and a one-page course brief. With an AI provider connected, it also drafts quizzes, discussion prompts, assignments, rubrics, module summaries, and slide outlines, and suggests rubric-based feedback on student work. Everything it writes is a clearly labeled draft for you to review.

Chalk runs on your own computer. There is no Chalk account, server, or tracking. Your files stay on your computer, except for the text sent to the AI provider you choose when you use an AI feature.

> **📘 New to Chalk? Start with the [Chalk Instructor Guide (PDF)](docs/chalk-instructor-guide.pdf).**
> It walks you through installing a free AI model on your own computer, downloading and starting Chalk, and setting up your first course, with screenshots. The same guide comes in every download, as **Chalk Instructor Guide.pdf** next to **Start Chalk**.

Chalk was built by an MSIS capstone team at the University of Utah's David Eccles School of Business (2026). It is maintained in this repository; see [Getting help](#10-getting-help).

---

## Contents

1. [What Chalk does](#1-what-chalk-does)
2. [Install and start Chalk](#2-install-and-start-chalk)
3. [Choose an AI provider (optional)](#3-choose-an-ai-provider-optional)
4. [Using Chalk, tab by tab](#4-using-chalk-tab-by-tab)
5. [Preparing your syllabus](#5-preparing-your-syllabus)
6. [Your course files](#6-your-course-files)
7. [Student data and privacy](#7-student-data-and-privacy)
8. [What it costs](#8-what-it-costs)
9. [Troubleshooting and error messages](#9-troubleshooting-and-error-messages)
10. [Getting help](#10-getting-help)
11. [For maintainers and developers](#11-for-maintainers-and-developers)

---

## 1. What Chalk does

| Feature | What you get | Needs an AI provider? |
|---|---|---|
| **Syllabus reading** | Reads your syllabus: course details, learning objectives, grading weights, and the week-by-week schedule. Checks that the term label matches the Week 1 date, a common copy-forward mistake. | No (a hard-to-read PDF can optionally be read with AI) |
| **Semester rollover** | Shifts every date to a new term, inserts that term's breaks, and shows a full preview with flags before anything is written. Produces an updated Word (or markdown) syllabus with your formatting untouched. | No* |
| **Canvas syllabus page** | Your Canvas syllabus page, filled in: course banner, instructor details, objectives, grading, schedule, and the standard help and accessibility sections. Paste it into Canvas's HTML editor. | No |
| **Course brief** | A one-page overview of the course, rebuilt automatically after every change. | No |
| **Content drafts** | Quizzes, discussion prompts, rubrics, module summaries, and slide outlines, grounded in your own source materials. | Yes |
| **Assignment Creator / Enhancer** | Drafts a new assignment, or improves an existing one, aligned with an educational framework (Backward Design by default). | Yes |
| **Grading Assistant** | Suggests rubric-based scores and feedback on a student submission. You review and decide every grade. Read [section 7](#7-student-data-and-privacy) before using it on real student work. | Yes |
| **Metrics** | AI cost, rollover history, mistakes caught, and a downloadable evaluation report. | No |

\*Only if you lengthen a course during rollover and ask the AI to draft topics for the new weeks. Without a provider, those weeks are added as clearly marked placeholders.

### What's free

Most of Chalk never calls an AI model, so it costs nothing and nothing leaves your computer. You can use all of this without an AI provider: on the welcome screen, click **Skip for now**.

| Free: no AI provider, no cost, works offline | Where |
|---|---|
| Reading a Word (.docx) or markdown (.md) syllabus | Upload |
| Reading a PDF syllabus with **Read it on this computer** (the default) | Upload |
| Checking that the term label matches the Week 1 date | Upload |
| Reviewing and correcting course details, grading weights, and every week, including dating a schedule that has no dates | Review |
| Rolling a course over to a new term: new dates, the new term's breaks, holiday warnings, a full preview, and the updated syllabus | Rollover |
| Lengthening or shortening a course at rollover (added weeks get placeholder topics to fill in) | Rollover |
| The Canvas syllabus page and the course brief | Export |
| Reading, downloading (Word, PDF, markdown), and deleting drafts you've already saved | Drafts |
| Costs, rollover history, error counts, and the evaluation report | Settings → Metrics |
| Opening, creating, and switching between courses | Launch screen (**All courses**, top left) |

These use the AI provider, and each one says so before it runs:

| Uses the AI provider (sends text to the provider; a few cents with a paid provider, free with Ollama) | Where |
|---|---|
| Generating a quiz, discussion prompts, an assignment, a rubric, a summary, or slides. The estimated maximum cost is shown before you click **Generate**. | Generate |
| **Read it with AI** for a PDF whose layout the free reader can't follow. The cost per page is shown next to the option. | Upload |
| "Draft topics for the added weeks with AI" when you lengthen a course. Untick it to add placeholder weeks for free. | Rollover |
| Analyzing a student submission | Grading Assistant |

## 2. Install and start Chalk

The [Instructor Guide](docs/chalk-instructor-guide.pdf) covers these steps with screenshots.

### 2a. What you need

- A Windows 10 or 11 PC, or a Mac (Apple silicon or Intel).
- **Nothing else to install.** The download carries its own copy of Python and everything Chalk needs, and it doesn't need administrator rights.
- An AI provider is optional. See [section 3](#3-choose-an-ai-provider-optional).

### 2b. Download

1. Go to the **[Releases page](https://github.com/atgko/chalk/releases)** and find the latest release at the top.
2. Under **Assets**, download the zip for your computer:
   - **Windows:** `Chalk-<version>-windows-x64.zip`
   - **Mac with Apple silicon (M1 or later):** `Chalk-<version>-macos-arm64.zip`
   - **Older Intel Mac:** `Chalk-<version>-macos-x64.zip` (**Apple menu → About This Mac** shows which you have)
3. Unzip it (Windows: right-click → **Extract All**; Mac: double-click). Put the folder somewhere **outside OneDrive, iCloud Drive, or Dropbox**, for example `C:\Users\<you>\Chalk`. Sync apps interfere with Chalk's files and make it slow or fail.

The `Chalk` folder contains **Start Chalk** (`Start Chalk.bat` for Windows, `Start Chalk.command` for Mac), **Chalk Instructor Guide.pdf**, a short **Read me**, and an `app` folder with Chalk's own files, which you don't need to open.

### 2c. Start it

**Double-click `Start Chalk.bat`** (Windows) or **`Start Chalk.command`** (Mac). Your browser opens on Chalk.

- **Windows, the first time:** if a blue **"Windows protected your PC"** box appears, click **More info → Run anyway**. This is expected for files downloaded from the internet.
- **Mac, the first time:** macOS says *"Start Chalk.command" Not Opened*. Click **Done** (not Move to Trash). Open **System Settings → Privacy & Security**, scroll down to **Security**, and click **Open Anyway** next to the message about Start Chalk.command. Confirm with your password or Touch ID, then click **Open Anyway** again. You only do this once. On a university-managed Mac, IT may have turned **Open Anyway** off; if so, ask them.
- **Mac download says it's for the other kind of Mac?** Download the other Mac zip (2b).

A small console window stays open while Chalk runs. Minimize it if you like, but don't close it: closing it stops Chalk.

On first start, the welcome screen asks you to connect an AI provider ([section 3](#3-choose-an-ai-provider-optional)), or click **Skip for now**. You can connect one later under **Settings → AI Provider**.

### 2d. Updating Chalk

Download the new release and replace your whole Chalk folder with it. Your courses are saved in **Documents → Chalk Courses**, not in the Chalk folder, so they carry over, and so does your saved AI provider.

A course keeps its own copy of the academic calendar and AI prices from when it was created. If an older course is missing a newly added term, Rollover still works: choose **Another term** and enter the first day of classes.

## 3. Choose an AI provider (optional)

You only need an AI provider to generate drafts and use the Grading Assistant. Pick one on the welcome screen or under **Settings → AI Provider**. Chalk tests every change with a short call before saving it, and saves your key once, in your computer's password store (Windows Credential Manager or the Mac Keychain), for every course.

| Provider | Cost | Where your text goes | Good to know |
|---|---|---|---|
| **Local model (Ollama)** | Free | Stays on your computer (or a university server you point it at) | Free download from [ollama.com](https://ollama.com/download/). Slower, and small models write weaker drafts than OpenAI or Anthropic. The Instructor Guide (Part A) sets it up step by step. |
| **OpenAI** | A few cents per draft, billed to your own API account | OpenAI | Needs an **API key** from [platform.openai.com](https://platform.openai.com/) (API keys). This is separate from a ChatGPT login or subscription, and API use is billed separately. |
| **Anthropic Claude** | A few cents per draft, billed to your own API account | Anthropic | Needs an API key from [console.anthropic.com](https://console.anthropic.com/). Not licensed institution-wide at the University of Utah: you use a personal key and pay your own usage. |
| **Google Gemini** | Among the cheapest hosted options | Google | Key from [aistudio.google.com](https://aistudio.google.com/) (Get API key). **Not sanctioned by the University of Utah**: course materials only, never student work. |

**Setting up Ollama, in short** (the Instructor Guide has screenshots):

1. Download and install Ollama from [ollama.com/download](https://ollama.com/download/).
2. Open PowerShell (Windows) or Terminal (Mac) and run `ollama pull llama3.2:3b` to download a small model (about 2 GB). `ollama list` shows it when it's done.
3. In Chalk, choose **Local model (Ollama)** and click **Find Ollama**. Chalk fills in the address and lists the models you've downloaded. Pick one and click **Test connection**.

Ollama keeps running in the background whenever your computer is on. A larger model (for example `llama3.1:70b`) writes better drafts but needs a powerful machine or a university GPU server; ask your IT group if one is available. Test any model on a sample week before relying on it.

## 4. Using Chalk, tab by tab

### The launch screen

Click **All courses** (top left) at any time to get here.

- **Start a new course:** type a name (for example `IS-6640-Fall-2027`) and click **Create project**. It's saved in **Documents → Chalk Courses**. To save it elsewhere, open **Save it somewhere else**.
- **Open a course:** pick it under **Your projects** (most recently used first) and click **Open**. For a course kept somewhere else, paste or browse to its folder under **Open an existing course**; Chalk lists it with the others from then on. **Show the courses folder** opens the Chalk Courses folder.

**Keeping courses in OneDrive** works, so you can open them on more than one computer. (Only the Chalk app itself should stay outside OneDrive.) Four things to know:

- In File Explorer or Finder, right-click the courses folder and choose **Always keep on this device**, so Chalk can read the files without a connection.
- Use a course on one computer at a time, and let OneDrive finish syncing before you switch.
- Enter your AI key once on each computer. It's normally kept in that computer's password store, not in the course folder.
- On a second computer, if a course isn't listed, browse to its folder once.

Inside a course, the tabs are grouped. **Build** holds the course work, in order: Upload, Review, Rollover, Generate, Drafts, and Export. **Grading Assistant** stands on its own, since it doesn't need a course. **Settings** holds AI Provider, Metrics, and More settings. Rollover, Generate, Export, and Metrics unlock once a course has been read and saved. The footer always shows your AI provider and the course's AI cost to date.

### Upload

Choose your `.docx`, `.md`, or `.pdf` syllabus and click **Extract course**. For a PDF, first pick how Chalk should read it ([section 5](#5-preparing-your-syllabus)). If the term label doesn't match the Week 1 date (for example, "Spring 2026" with an August Week 1), you'll see a warning: fix the syllabus and upload it again, or click **Continue anyway**. If the document has more than one table that looks like a schedule, you'll be asked to pick the right one.

### Review

Check what Chalk read: course details, learning objectives, grading weights, and every week. Type into any blank or wrong field. If the schedule has no dates (e.g. "Meeting 1" to "Meeting 10"), pick the **Session** the course starts in, or type the **Week 1 date**, and the other weeks follow, one week apart, skipping breaks. Credits can be a decimal, like 1.5. Change **Duration (weeks)** here to lengthen or shorten the course at the next rollover. Click **Confirm and save**. Nothing is saved until you do.

### Rollover

1. **Pick the target term.** It defaults to the same season next year. For a term that isn't in Chalk's calendar, choose **Another term** and enter the first day of classes.
2. **Session** is for programs that split the term into three 5-week sessions: pick **Session 1**, **2**, or **3** (5 weeks, e.g. a 1.5-credit course), **Sessions 1–2** or **2–3** (10 weeks), or **Full term**. Summer has no sessions; choose the **Full summer term (12 weeks)** or **10 weeks** instead.
3. **Class meets on:** pick the days the class meets in the new term (pre-filled from your syllabus). Holiday and break warnings then appear only when one lands on a class day. For a schedule with a row per class meeting (e.g. Tue and Thu), pick one day per meeting.
4. **Breaks:** each of the term's breaks has a toggle. Switch one off if your class meets through it.
5. Click **Preview rollover** to see every week's old and new date, plus flags for anything to check by hand: a week landing on a holiday or break, a changed course length, or due dates near the daylight-saving change.
6. Click **Confirm rollover** to write the files.

Rollover changes only dates, the term, and break rows. It never renumbers quizzes, exams, or labs, and previous versions are archived, never overwritten.

### Generate

Choose a content type: quiz, discussion prompts, assignment, rubric, summary, or slides. Then choose the week (or, for a rubric, the assignment name and description) and tick the **source materials** to ground the draft in ([section 6](#source-materials)). Every draft needs at least one source file of your own, so the content comes from what you teach rather than the AI's general knowledge.

- **Course level** sets how demanding the draft is: lower-division undergraduate, upper-division undergraduate, or graduate. It starts from the course number, and you can change it.
- **Assignment Creator / Enhancer:** choose **Create a new assignment** or **Improve an existing assignment** (paste it or upload it). The more context you give, the more tailored the result. Assignments follow the educational framework chosen under **Settings → More settings**: Backward Design (the default), Fink's Taxonomy of Significant Learning, Constructive Alignment, or None. Tick **Include a task where students use AI as part of their learning** to add a task where students use an AI tool, document how, and reflect on its limits.
- The **estimated maximum cost** is shown before you click **Generate**.

The draft appears for review. Pick a **File type** (Word, PDF, or markdown; slides are always markdown) and click **Save**: the file goes into the course's `outputs` folder, for example `outputs/quizzes/week-3-quiz.docx`, next to the syllabus. **Regenerate** makes a new one (after asking), and **Discard** throws it away. If a draft already exists for that week, you're asked before it's replaced, and the old one is archived. Chalk keeps its own markdown copy of each draft in the course's `drafts` folder for the Drafts tab; it starts with an "AI-generated draft — review and edit before use" banner, which the Word and PDF files leave out, since they're meant for students.

### Drafts

Every draft you've saved, grouped by type and in week order. Open one to read it, open the files saved from it (**Open week-3-quiz.docx**), or save it into the course folder as another file type. **Show** narrows the list to one type. To delete a draft, tick the confirm box and click **Delete**; Chalk's copy is archived, so it can still be recovered, and the Word or PDF files you saved stay where they are.

### Export

Every output, grouped as Syllabus, Course materials, and Course brief. Click one to open it in Word or your PDF reader, straight from the course folder, so there's only ever one copy to edit. **Open the folder** shows the files on your computer, and **Download everything (.zip)** is for sending them to someone. If a file is open in Word (or OneDrive is still syncing it), the zip leaves it out and says so in a NOT-INCLUDED.txt inside, and a rollover asks you to close it first.

The **Canvas syllabus page** is shown in a box with a copy button. In Canvas, open your syllabus page, switch the editor to HTML view, and paste it in place of the template. Chalk rebuilds the Canvas page and course brief on every save and rollover; to rebuild them by hand, open **Canvas page or course brief out of date?** at the bottom.

### Grading Assistant

Upload a student submission (PDF, Word, or text), paste the assignment instructions and grading rubric, and optionally add grading instructions. **Grading strictness** sets how the rubric is read: **Lenient** gives the benefit of the doubt and encouraging feedback, **Strict** gives credit only for what the submission clearly shows, with direct feedback, and **Standard** sits between them. Chalk suggests a score per criterion, the evidence it found, and feedback for the student. These are suggestions only: you review and decide every grade.

**Before using it on real student work, read [section 7](#7-student-data-and-privacy).**

### Settings

- **AI Provider:** change your provider, model, or key. Every change is tested before it's saved.
- **Metrics:** total AI cost, rollovers, consistency-check catches, extraction errors, drafts by type, and rollover history. **Download evaluation report** gives a one-page summary.
- **More settings:** the educational framework for assignments, and the list of outside links Chalk uses.

## 5. Preparing your syllabus

Chalk reads most syllabi as they are. What it needs:

- **The term near the top**, with a four-digit year (e.g. `Fall 2026`). That's the only required detail. It can be in a `Term:` / `Semester:` line or in the title line (e.g. `Networking and Servers – Online Fall 2026`).
- **A schedule table.** In Word, the first column has labels like `Week 1 (8/24)` or `Week 1 (Jan. 6)`, with break rows like `Fall Break (10/10 - 10/18)`. The schedule can be split across several tables (one per module), as long as the week numbers continue. A column headed like `Assignment Due` is read as assignments. A schedule without dates works too, if its first column is headed Week, Meeting, Session, Module, Class, Lesson, or Unit and numbered 1, 2, 3. In markdown, use a table with the header `| Week | Dates | Topic | Major Work |`.
- **Picked up when present:** course title and number, section, credits, instructor, meeting pattern, a "Learning Objectives" heading followed by the objectives, a grading table (with a `Weight`, `%`, or `Points` column), and a table of university dates. Anything Chalk can't find is left blank for you to fill in on the Review tab.

Rollover keeps each date's style (`Jan. 6` stays a month name) and changes nothing else in your document: formatting, other text, and other tables are untouched.

**PDF syllabi.** Chalk turns the PDF into a Word file once and works from that, so you get an editable Word syllabus after rollover. It also writes a PDF copy with only the dates and term changed, when it can change every date exactly. Two ways to read a PDF:

- **Read it on this computer** (the default). Free, and nothing leaves your computer. Works when the schedule is a table with ruled lines and `Week N (date)` labels.
- **Read it with AI.** For layouts the first option can't follow. It sends the syllabus text to your AI provider and costs a few cents per page (shown before you choose).

Either way, check the Review tab. Scanned PDFs (pictures of pages) have no text to read: save the original as Word instead. Chalk reads Word files most reliably; in Google Docs, use **File → Download → Microsoft Word**.

## 6. Your course files

Each course is a folder in **Documents → Chalk Courses**. You don't need to open it, but it's yours:

```
IS-6640-Fall-2027/
  course.json        The course as Chalk read it; every output is built from it
  source/            Your syllabus and source materials
  outputs/
    syllabus.docx    Rolled-over Word syllabus (syllabus.md for markdown)
    canvas.html      Canvas syllabus page
    course-brief.md  One-page course overview
    quizzes/  discussions/  assignments/  rubrics/  summaries/  slides/
                     The course materials you saved, as Word, PDF, or markdown
    .archive/        Every previous version, timestamped
  drafts/            Chalk's markdown copy of each draft, for the Drafts tab
  prompts/           The instructions Chalk gives the AI, editable as plain text
  data/              This course's copy of the academic calendar
```

- **Nothing is ever overwritten.** The previous version of any file is moved into an `.archive` folder with a timestamp first. To restore one, copy it back and remove the timestamp from its name.
- **Backing up** a course is copying its folder. To move to a new computer, copy the Chalk Courses folder across.
- **Changing how drafts are written:** the `prompts` folder holds one plain-text file per draft type. You can edit the wording in any text editor; see [REFERENCE.md](REFERENCE.md#5-customizing-prompt-templates) for the rules.

### Source materials

Source materials are your own slides, notes, summaries, excerpts, and handouts (PowerPoint, PDF, Word, markdown, or plain text). From PowerPoint, Chalk reads each slide's text and speaker notes, in slide order; pictures and charts on a slide aren't read, so put the point of a chart in its notes. Older `.ppt` files need saving as `.pptx` first (in PowerPoint: **File → Save As → PowerPoint Presentation**). On the Generate tab, open **Add source materials**, choose files, and click **Add to project**. Then tick the ones relevant to the week you're generating for. Up to about 24,000 characters of them are used per draft; anything beyond that is cut off with a note. Scanned PDFs contribute nothing.

**Don't add whole textbooks** (copyright): add your own summaries or short excerpts. **Never add student work, grades, rosters, or emails** to source materials.

## 7. Student data and privacy

- **Everything stays local.** Courses, syllabi, drafts, and the metrics log live in folders on your computer. There is no Chalk server, account, or telemetry.
- **What goes to the AI provider:** only when you use an AI feature (section 1, "What's free"), and only the text that feature needs: for a draft, the course title, learning objectives, the week's topics, your options, and the source materials you ticked. Nothing is sent when you read a Word or markdown syllabus, roll over, or export. With Ollama on your own computer, nothing leaves it at all.
- **Your API key** is stored in your computer's password store (Windows Credential Manager or the Mac Keychain), not in a file. To remove it, delete the **Chalk** entry there.
- **Course materials only, everywhere except the Grading Assistant.** Upload syllabi and your own materials. Never upload student work, grades, rosters, emails, or anything that identifies a student to Upload or Generate.
- **The Grading Assistant sends the whole student submission to your AI provider.** Chalk does not remove names, IDs, or other identifying details. With **Ollama on your own computer**, the submission never leaves it. With OpenAI, Anthropic, or Gemini, it goes to that company. Under FERPA, use a hosted provider for student work only if the university has approved it for student data; as of December 2026, none of the providers Chalk supports has that approval. Check with your department or the university's IT/privacy office before grading real submissions with a hosted provider, and remove names and IDs yourself in any case.
- **You decide every grade.** The Grading Assistant only suggests scores and feedback against your rubric.
- **The metrics log** records counts, costs, file names, and timestamps, never the content of your syllabus, drafts, or student work.
- **Review everything.** Every generated file is labeled as an AI draft. You're responsible for its accuracy before sharing it with students.

## 8. What it costs

Chalk itself is free. Reading syllabi, rollover, exports, and metrics never cost anything. With **Ollama**, AI features are free too.

With a paid provider, you (or your department) use your own API key and pay the provider directly; Chalk never sees a bill. Chalk shows the estimated maximum cost before every AI call, and the running total in the footer and on the Metrics tab. Rough costs from the team's test runs in November 2026:

| What | Cheaper model (Claude Haiku, GPT-4o mini) | Most capable model (Claude Sonnet, GPT-4o) |
|---|---|---|
| A quiz, discussion, rubric, or summary | under 1¢ each | 2–4¢ each |
| Reading a 10-page PDF syllabus with AI | about 4¢ | about 26¢ |

A course that generates a quiz and a discussion for each of 15 weeks costs about 20¢ a term on a cheaper model and about $1 on the most capable one. Grading sends each whole submission, so check the cost of one on the Metrics tab before grading a whole class. To cap spending, set a limit in the provider's own billing settings.

## 9. Troubleshooting and error messages

### Common problems

| What you see | What to do |
|---|---|
| **"Windows protected your PC"** | Click **More info → Run anyway**. Expected for files downloaded from the internet. |
| **Mac: "Start Chalk.command" Not Opened** | **System Settings → Privacy & Security → Open Anyway** (section 2c). Needed once. |
| The browser didn't open | Open the address printed in the console window (usually `http://localhost:8501`). |
| The page shows grey bars and never loads | Wait a few seconds. If it never finishes, close the console window and double-click Start Chalk again. |
| The Chalk window opens but closes immediately | Try again. If it keeps closing, download the release zip again and replace the Chalk folder. |
| Everything is very slow | Move the Chalk folder out of OneDrive, iCloud, or Dropbox, and close other heavy applications. |
| **"Could not reach the local model…"** | Ollama may have stopped. Open PowerShell or Terminal and run `ollama serve`, then try again. |
| `ollama --version` shows an error | Restart your computer and try again. If it still fails, run the Ollama installer again. |
| **"Could not reach the LLM provider"** | Network problem or wrong key. Everything except AI features still works. Check **Settings → AI Provider**. |
| A red box: **"Something unexpected went wrong"** | Your files were not changed. Copy the text from the console window and report it ([section 10](#10-getting-help)). |

### Syllabus reading

**"No schedule table found. Make sure your syllabus has a table with 'Week' (or a numbered 'Meeting' column) in the first column, then try again."**
Chalk looks for a table with "Week" in the first column: labels like `Week 1 (8/24)` in Word, or a `| Week | Dates | ... |` header in markdown. A schedule with no dates works too, if its first column is headed Week, Meeting, Session, Module, Class, Lesson, or Unit and numbered 1, 2, 3. Otherwise, reformat it as a standard table and upload again.

**"This syllabus's schedule has no dates" on the Review tab**
Chalk dated the weeks one week apart from the term's first day of classes, skipping multi-day breaks. Change **Week 1 date** if the course starts later, and the other weeks follow.

**"Multiple possible schedule tables were found. Choose the correct one below."**
Pick the real schedule; each option shows its first rows. If you see "That table choice is no longer valid", upload the syllabus again.

**The term label mismatch warning appeared.**
Check whether the term label or the schedule dates are wrong, and fix whichever is incorrect. It's easy to update one and forget the other. If both are right, choose **Continue anyway**.

**"Could not find the term (for example 'Fall 2026') near the top of the syllabus."** / **"Could not determine the academic year from the term '…'."**
Add a line like `Term: Fall 2026` near the top, with a four-digit year, or put the term in the title line.

**"Could not determine the dates for the break row …" / "Could not determine the date for week N …"**
Break rows need a date range such as `Fall Break (10/10 - 10/18)` (Word) or `10/10 - 10/18` in the Dates column (markdown). Week rows need dates like `8/24 - 8/30`.

**"Could not read '…' as a week number in the schedule table."**
In a markdown schedule, the Week column must hold a number, or `-` for a break row.

**"The schedule table was found but contains no week rows."**
Add at least one week row below the table's header.

**"This Word file is protected. Remove the password in Word (Review > Protect Document) and re-upload."**
Remove the protection in Word, save, and upload again.

**"This file doesn't look like a plain-text markdown file."**
Save the `.md` file as UTF-8 text (most editors have this under "Save with encoding").

**"Unsupported file type '…'. Upload a .docx, .md, or .pdf syllabus."**
Save a `.doc` syllabus as `.docx` first.

**"This PDF has no text Chalk can read — it's probably a scanned image."**
Open the original document and save it as Word, or as a PDF with text.

**"Chalk couldn't open this PDF."**
It's password-protected or damaged. Save a copy without the password, or save the original as Word.

**"No schedule table found…" after reading a PDF on this computer**
The schedule isn't a ruled table Chalk can follow. Try **Read it with AI**, or save the PDF as Word and fix the table there.

**"The AI's reading of this PDF didn't come back in a form Chalk can use."**
Trying again often works, or use **Read it on this computer**.

**"This syllabus is too long for the AI to read in one go…"**
Choose **Read it on this computer**, or save the original as Word and upload that.

**"Chalk couldn't read this PDF either way."** / **"The AI couldn't find a week-by-week schedule in this PDF."**
Open the original document (Word, Google Docs, Pages), save it as .docx, and upload that. Chalk reads Word files most reliably.

**"course.json couldn't be read — it may have been edited by hand."**
Restore the previous version from the course's `.archive` folder, or upload the syllabus again.

### Rollover

**"That term isn't in the calendar data yet. Enter the first day of classes below and we'll calculate the rest."**
Enter the first day of classes and rollover works normally.

**My course runs 12 weeks, not 10. How do I change it?**
Change **Duration (weeks)** on the Review tab (then **Confirm and save**) or on the Rollover tab. Rollover adds or drops weeks and flags the change.

**"The course has N weeks in the schedule but duration_weeks says M…"**
A flag, not an error: the course length you set differs from the schedule, so rollover will add or drop weeks. Check them before confirming.

**The dates look wrong after rollover.**
The preview shows every change before anything is written. If you already confirmed, the previous versions are in the course's `outputs/.archive` folder with timestamps. Copy them back to restore.

**"The original syllabus (…) is missing, so the rolled-over copy can't be written."**
Rollover edits a copy of the syllabus kept in the course's `source` folder. If it was deleted or moved, upload the syllabus again.

### AI provider

**"The OpenAI API key was not accepted…"** / **My OpenAI key works in ChatGPT but Chalk says it's invalid.**
ChatGPT and the OpenAI API use separate credentials. Create an API key at platform.openai.com under API keys.

**"Your OpenAI account has no API credits…"**
API use is billed separately from a ChatGPT subscription. Add credits at platform.openai.com under Billing.

**"The Anthropic API key was not accepted…"** / **"The Gemini API key was not accepted…"**
Create or copy a key at console.anthropic.com (Anthropic) or Google AI Studio (Gemini; keys usually start with `AIza`) and enter it in Settings.

**"… refused this request (error 403) …"**
The provider recognized the key but won't run the request: usually the key is restricted, your account can't use the chosen model, or the service isn't offered on your network (try without a VPN). The "Provider said:" part gives the exact reason.

**"The LLM provider is temporarily unavailable after several attempts."**
Chalk already retried. Wait a minute and try again.

**"Unexpected error from LLM provider: …"**
Usually a model the provider doesn't recognize or has retired. Choose another model under **Settings → AI Provider**.

**"Connect an AI provider under Settings → AI Provider to generate content."**
Set up a provider ([section 3](#3-choose-an-ai-provider-optional)). Reading, rollover, and export don't need one.

**The cost says "unknown (no cost rate for this model…)".**
Chalk doesn't have a price for that model, so it can't add up its cost. The model still works.

### Drafts

**"A [type] already exists for Week [N]. Generating a new one will archive the old version. Continue?"**
Confirm to replace it. The old draft is archived, not lost.

**"A rubric needs an assignment name and a description of the assignment."**
Enter both, or upload the assignment description as a file.

**"'…' can't be added. Supported source files: .pdf, .docx, .pptx, .md, .txt."**
Convert the file to one of those types first.

**"'…' is an older PowerPoint file, which Chalk can't read."**
In PowerPoint, choose **File → Save As → PowerPoint Presentation (.pptx)** and add that file.

**"… is open in another program, or OneDrive is still syncing it, so Chalk can't replace it."**
Close the file in Word (or wait a moment for OneDrive to finish), then try again. Nothing was changed: a rollover replaces all its files or none.

**"Chalk can't use … right now."**
Another program is holding the file, or it's in OneDrive but not on this computer and you're offline. Check that OneDrive is running and has finished syncing, then click **Try again**. Your course is still there.

**"This course's folder has another copy of its saved details…"**
The course was changed on two computers before OneDrive finished syncing, so OneDrive kept both versions. Chalk uses `course.json`. Delete the other copy, or, to use it instead, move `course.json` out of the folder and rename the other copy to `course.json`.

**"The prompt template … is missing {…}."** / **"The prompt template … couldn't be read."**
An edited file in the course's `prompts` folder lost a required `{placeholder}` or isn't plain text. Put it back, or delete the file to use Chalk's default ([REFERENCE.md](REFERENCE.md#5-customizing-prompt-templates)).

### Courses

**"'…' isn't a Chalk course project (no config.json)."**
Point at the course folder itself (the one containing `course.json`), or start a new course.

**"There's already a course project named … in …"**
Click **Open …** to open it, or choose another name. Chalk never overwrites a course.

**"A folder named '…' already exists here and isn't empty. Pick another name."** / **"'…' isn't a usable project name."**
Choose a name without slashes, like `IS-6640-Fall-2027`.

**"Upload and extract a syllabus first…"**
Rollover, Generate, and Export need a saved course. Start on the Upload tab.

## 10. Getting help

Report a problem or ask a question by opening an issue on **[GitHub](https://github.com/atgko/chalk/issues)** (a free GitHub account is needed), or ask whoever supports Chalk in your department. Please include:

1. what you were doing and what you expected,
2. the message Chalk showed, word for word,
3. Windows or Mac, and the Chalk version (in the name of the zip you downloaded),
4. the last 20 or so lines of the console window.

This repository is public: **never attach a syllabus with personal details, or anything about students, to an issue.** Send a syllabus privately if it's needed.

## 11. For maintainers and developers

- **[MAINTAINING.md](MAINTAINING.md):** what to update each term and each year (academic calendar, AI prices, links, Python), building and publishing a new download, and where problems go.
- **[REFERENCE.md](REFERENCE.md):** running from the source code, the command line, configuring a provider by hand, the academic calendar file, prompt templates, forking, and developing.
- **[GETTING-STARTED.md](GETTING-STARTED.md)** and **[DEMO.md](DEMO.md):** running Chalk from the source code with a sample course, and a guided walkthrough of it.
- **[CONTRIBUTING.md](CONTRIBUTING.md):** how changes are made. **DECISIONS.md** explains why things are the way they are; **BACKLOG.md** lists open work.
- **The instructor guide** is [`docs/chalk-instructor-guide.pdf`](docs/chalk-instructor-guide.pdf). Every release download includes it ([REFERENCE.md](REFERENCE.md#6e-the-instructor-guide)).
