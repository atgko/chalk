# Demoing Chalk

A 10–15 minute walkthrough for a sponsor or faculty audience, using the built-in demo course. Every sample file is synthetic and labeled as such.

## Before the meeting (5 minutes, the day before)

1. **Start it once.** Double-click **`Start Chalk Demo.bat`** (Windows) or **`Start Chalk Demo.command`** (macOS; the first time, approve it under System Settings → Privacy & Security → **Open Anyway**, see [GETTING-STARTED.md](GETTING-STARTED.md#3-start-the-demo)). The first run installs everything, which takes a couple of minutes and needs internet. Later starts take a few seconds.
2. **Connect an AI provider** on the welcome screen if you'll show generation. The key is saved only in the demo project, and it survives a demo reset. With no key, click **Skip for now**: everything except step 6 below still works.
3. **Do one practice generation** so you know the provider works from the meeting network.
4. **Reset the demo** so you start clean: run `python toolkit.py demo --reset` (with Chalk's `.venv` Python), then open **Chalk-Demo** on the launch screen.

On the day, double-click **`Start Chalk Demo`**. The browser opens on the demo course. Keep the black console window open (minimizing it is fine). Closing it stops Chalk.

Sample files for live uploads are in **`Documents/Chalk Courses/Chalk-Demo/try-these/`**. Have that folder open in File Explorer or Finder so the file dialog is quick to navigate. To show the PDF path, upload **`IS-6640-Fall-2026.pdf`** from the same folder: the sample IS 6640 syllabus as a PDF, which the free reader on Upload reads without an API key.

## The walkthrough

**1. It's local (30 s).** Point out the address bar: `localhost`. The syllabus, outputs, and API key never leave this computer. Only the text of a generation request goes to the AI provider, and only when you click Generate.

**2. What it read from the syllabus (1–2 min). Review tab.**
The IS 6640 Word syllabus was already extracted: course details, four learning objectives, grading weights that add up to 100%, and all 10 weeks, including the Fall Break row and the Week 1 note. *"Nothing is saved until you confirm, and duration is editable here if the course is changing length."*

**3. Next year's syllabus in seconds (3 min). Rollover tab.**
- The target term defaults to **Fall 2027**. Click **Preview rollover**.
- Every week moves to its new date (Week 1: Aug 24 → Aug 23). Fall Break 2027 (Oct 9–17) covers Week 8, so the preview says Week 8 and the weeks after it move a week later. (The project requirements' example only flagged it; since the Nov 10 UAT Chalk moves the weeks.) It also flags Labor Day landing on Week 3.
- *"It never renumbers quizzes or exams, and it never writes anything until you confirm."* Click **Confirm rollover**.
- Click **Syllabus (Word)** to open outputs/syllabus.docx in Word: the formatting is untouched, and only the dates changed.

**3b. A different season (1 min).** Change the target term to **Spring 2027** and preview again. The Fall Break row becomes **Spring Break (3/6 – 3/14)**, and the preview explains the swap: *"This is a Fall → Spring rollover, so breaks come from the Spring 2027 calendar."* It also flags MLK Day, Presidents Day, and Week 9 landing in Spring Break. (A teammate found the old behavior, which kept "Fall Break", while testing. It's fixed.)

**4. Canvas in one paste (1 min). Export tab.**
Show the Canvas HTML box and its copy button, plus **Download everything (.zip)**. The course brief is a one-page summary built automatically, with no AI and no cost.

**5. The bug it catches (1–2 min). Upload tab.**
Upload **`IS-6640-Spring-2026-term-label-bug.docx`** and click **Extract course**. The warning appears: *term label says Spring 2026, but Week 1 is August*. *"This is the real mistake that prompted the check: the label was updated but the schedule wasn't."* Click **Cancel**. The saved course is untouched. (The Metrics tab counts this as a consistency-check catch.)

**5b. A real-world syllabus (2 min). Upload tab.** Upload **`OSC-6660-Spring-2026-real-world-layout.docx`**. It's laid out the way real syllabi are, not the way Chalk first expected: no `Term:`-style labels, a 16-week schedule split across five module tables, dates like `Week 1 (Jan. 6)`, and a separate Assignment Due column. On **Review**, everything is filled in: title, OSC 6660, Spring 2026, 3 credits, Tuesday 6–9 pm, both professors, three objectives (the lead-in sentence skipped), four grading weights (the Total row ignored), and all 16 weeks with topics and assignments split out. Any blank detail can be typed in right there. *Don't* click Confirm and save, and point out the yellow note on the Rollover tab: it still shows the saved course until you do. To drop the unsaved upload, refresh the browser page (the saved demo course is untouched). (It's shaped after a real healthcare project management syllabus; the content is invented.)

**6. Drafting course materials (3 min). Generate tab.** *Needs the AI provider from setup.*
- Content type **Quiz**, **Week 3** (Protocols and subnetting), Format **mixed**, with 3 multiple choice and 2 short answer.
- Under **Source materials to use**, tick **week-3-subnetting-notes.md**. *"It grounds the quiz in the instructor's own notes, never a whole textbook."*
- Point at **Estimated cost: up to ~$0.0x** before clicking **Generate**.
- The draft opens with the **AI-generated draft** banner, followed by questions and an answer key. Click **Save**. It's written to `outputs/quizzes/week-3-quiz.docx`, next to the syllabus, and any previous version is archived. Open the **Drafts** tab: *"every saved draft is here, by type and week."*
- Optionally, show a **Rubric**: *"rubric drafting only; it never grades student work."*

**7. Evidence (1 min). Metrics tab.**
Total AI cost, rollovers, the consistency catch from step 5, and generations by type. **Download evaluation report** gives the same numbers as a document for reporting.

**8. Optional: the markdown path.** Upload **`IS-4490-Fall-2026.md`**, then Confirm and save on Review. This replaces the demo course, and you can reset afterwards. Roll it to Fall 2027: the preview flags due dates near the **daylight-saving change** for a human to check, and never edits time zones automatically.

## If something goes wrong

| Symptom | What to do |
|---|---|
| The browser didn't open | Open the address printed in the console window (usually http://localhost:8501). |
| "Could not reach the LLM provider" | The meeting network is blocking it. Skip step 6; everything else works offline. |
| You changed the demo and want it back | Run `python toolkit.py demo --reset`, then reopen it from the launch screen. |
| The console window shows an error on start | Close it and double-click the launcher again. If it persists, delete the `.venv` folder so the next start reinstalls. |
