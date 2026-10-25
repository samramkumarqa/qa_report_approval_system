# 🧾 QA Report Review Desk

**Human-in-the-loop QA status reports.** The AI drafts the release report from your test results; people review it
section by section, the AI revises what they send back, and nothing is shared until a **reviewer** and a different
**approver** sign it off. Every action is recorded in an **audit trail**.

**Live demo:** https://appreportapprovalsystem.streamlit.app

## Why

AI can write a stakeholder report in seconds, but a wrong number or a "Go" with an open payment bug in a release
report is expensive. This app keeps a person in control of every sentence that leaves the QA team:

| Problem with AI-written reports | What the desk does |
|---|---|
| Invented numbers | The **Test results** section is written by code from the data, not by the AI. AI sections are checked for numbers that aren't in the data and flagged 🚩 |
| Risky recommendation | Flags a **Go** recommendation while product or high-severity bugs are open, and a recommendation that doesn't start with the decision |
| Missing issues | Flags open issues from the data that the defects section doesn't mention |
| "Approve all" by habit | A flagged section can't be approved until the reviewer ticks that they checked the flags |
| One person ships it | **Four-eyes rule:** reviewer signs first, approver must be a different person; the approver can send sections back |
| No accountability | Audit trail of who drafted, approved, edited, rejected, requested changes and signed, with time and comment |

## How it works

```
draft ──▶ review ◀──────────────┐        (LangGraph interrupt: waits for a person)
            ├─ request changes ─▶ revise  (AI rewrites only those sections, using the reviewer's comment)
            ├─ some pending ────▶ review
            └─ all decided ─────▶ sign-off (interrupt: reviewer, then a different approver)
                                   ├─ approver sends sections back ─▶ review
                                   └─ both signed ─▶ export (Word / Markdown, approved sections only)
```

- **LangGraph** `interrupt()` / `Command(resume=…)` pauses the workflow for each human decision.
- **SQLite checkpointer**: a review survives page reloads and restarts and can be reopened by its id (`?review=…`).
- **Groq** (GPT-OSS 120B / 20B) with strict JSON-schema output for the draft and each revision.
- Answers are validated *before* the graph resumes, so a bad submission never gets stuck in the checkpoint.
- **Metrics**: how many AI sections were accepted as written, edited by a person, revised by the AI or rejected.

## Input

- The JSON report from the [Test Failure Analyzer](https://github.com/samramkumarqa/QA_failureAnalyzer)
  (failure groups, root causes, flaky tests, trend), or
- a test-results CSV with `test, status` and optional `module, error, defect, severity`.

Both samples are in `samples/`.

## Run locally

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # add your free Groq key
streamlit run app.py
pytest -q                     # offline: the AI is faked, the Groq SDK call is mocked at the HTTP layer
```

## Project layout

```
app.py            Streamlit UI: draft, review, sign-off, export, audit
rd/facts.py       Loads analyzer JSON / CSV into facts; writes the Test results section
rd/writer.py      Groq writer (draft, revise) and the automatic checks that raise flags
rd/graph.py       LangGraph workflow + the validated API the UI calls
rd/export.py      Markdown, Word (.docx) and audit-trail export
tests/            Workflow, validation, four-eyes, flags, export, Groq request, Streamlit AppTest
```

Built with Python · LangGraph · Groq · Streamlit · python-docx
