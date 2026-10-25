"""QA Report Review Desk: the AI drafts a QA status report; people approve, edit, reject or request
changes section by section; the AI revises; a reviewer and a different approver sign it off."""

import os
import sqlite3
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver

from rd import writer as writer_mod
from rd.export import audit_markdown, to_docx, to_markdown
from rd.facts import InputError, load_facts, results_text
from rd.graph import ReviewError, build_graph, metrics, stage, start_review, submit_review, submit_signoff
from rd.writer import MODELS, SECTIONS

ROOT = Path(__file__).parent
SAMPLES = {"Test Failure Analyzer report (3 nightly runs)": ROOT / "samples" / "failure-analysis.json",
           "Test results CSV (15 tests)": ROOT / "samples" / "test-results.csv"}
DB = os.getenv("RD_DB", str(ROOT / "reviews.db"))
STATUS = {"pending": "⏳ Pending", "approved": "✅ Approved", "rejected": "🚫 Rejected",
          "changes_requested": "✏️ Changes requested"}
ACTIONS = {"keep": "Decide later", "approve": "Approve", "edit": "Edit and approve",
           "request_changes": "Request changes (AI revises)", "reject": "Reject (leave out of the report)"}
load_dotenv()

st.set_page_config(page_title="QA Report Review Desk", page_icon="🧾", layout="wide")


def configured_key() -> str:
    try:
        key = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        key = ""
    return key or os.getenv("GROQ_API_KEY", "")


@st.cache_resource
def checkpointer():
    return SqliteSaver(sqlite3.connect(DB, check_same_thread=False))


@st.cache_resource
def get_graph(key: str, model: str):
    return build_graph(writer_mod.GroqWriter(key, model), checkpointer())


# ---------------------------------------------------------------- sidebar

with st.sidebar:
    st.header("Settings")
    key = configured_key()
    if key:
        st.success("Groq API key configured", icon="🔑")
    else:
        key = st.text_input("Groq API key", type="password", help="Free at console.groq.com. Not stored.")
    model = st.selectbox("Model", list(MODELS), format_func=lambda m: MODELS[m])
    st.divider()
    user = st.text_input("Your name", key="user_name", help="Recorded in the audit trail. (Demo: no login.)")
    st.divider()
    rid = st.query_params.get("review", "")
    if rid:
        st.markdown(f"**Review id:** `{rid}`")
        st.caption("Bookmark this page to come back to the review.")
        if st.button("Start a new review"):
            st.query_params.clear()
            st.rerun()
    other = st.text_input("Open a review by id")
    if other and st.button("Open"):
        st.query_params["review"] = other.strip()
        st.rerun()
    st.caption("Built with LangGraph · Groq · Streamlit")

st.title("🧾 QA Report Review Desk")
st.markdown("The AI drafts the **QA status report** from your test results. You review it **section by section**: "
            "approve, edit, reject, or **request changes** that the AI makes. Nothing is shared until a **reviewer** "
            "and a different **approver** sign it off. Every action is in the **audit trail**.")

if not key:
    st.warning("Add a Groq API key in the sidebar to start.")
    st.stop()
graph = get_graph(key, model)
rid = st.query_params.get("review", "")
current, values = stage(graph, rid) if rid else ("new", {})

# ---------------------------------------------------------------- 1 · new review

if current == "new":
    st.subheader("1 · Test results")
    c1, c2 = st.columns([3, 2])
    up = c1.file_uploader("Test Failure Analyzer JSON or test-results CSV", type=["json", "csv"])
    pick = c2.selectbox("…or a sample", ["(none)"] + list(SAMPLES))
    facts = None
    try:
        if up is not None:
            facts = load_facts(up.name, up.getvalue())
        elif pick != "(none)":
            facts = load_facts(SAMPLES[pick].name, SAMPLES[pick].read_bytes())
    except InputError as e:
        st.error(str(e))
    if not facts:
        st.stop()
    with st.expander("What the data says (the facts the AI must stick to)", expanded=False):
        st.markdown(results_text(facts))
        if facts["issues"]:
            st.dataframe(pd.DataFrame(facts["issues"])[["id", "title", "category", "status", "tests_affected"]],
                         hide_index=True, width="stretch")
    st.subheader("2 · Release")
    a, b, c, d = st.columns(4)
    ctx = {"project": a.text_input("Project", "Swag Labs web shop"), "release": b.text_input("Release", "2.5"),
           "environment": c.text_input("Environment", "Staging"), "period": d.text_input("Test period", "21–23 Oct 2026")}
    notes = st.text_area("Notes for the report (optional)", placeholder="e.g. Safari not tested; payment sandbox was down on 22 Oct")
    if notes.strip():
        ctx["notes"] = notes.strip()
    if st.button("✍️ Draft the report with AI", type="primary"):
        new_id = uuid.uuid4().hex[:8]
        with st.spinner("The AI is drafting the report…"):
            try:
                start_review(graph, new_id, facts, ctx)
            except Exception as e:
                st.error(f"Drafting failed: {str(e)[:400]}")
                st.stop()
        st.query_params["review"] = new_id
        st.rerun()
    st.stop()

# ---------------------------------------------------------------- shared header

secs = values["sections"]
ctx = values["context"]
m = metrics(values)
st.subheader(f"{ctx.get('project', '')} {ctx.get('release', '')} · {ctx.get('environment', '')}")
cols = st.columns(5)
cols[0].metric("Stage", {"review": "Review", "signoff": "Sign-off", "done": "Signed off"}[current])
cols[1].metric("Sections decided", f"{sum(s['status'] in ('approved', 'rejected') for s in secs.values())}/{len(secs)}")
cols[2].metric("AI accepted as written", f"{m['accepted_as_is']}/{m['ai_sections']}")
cols[3].metric("Revised by AI on request", m["revised_by_ai"])
cols[4].metric("Open flags", m["flags_open"])
if values.get("decision"):
    st.markdown(f"**AI's recommendation:** {values['decision']}")


def section_view(s, show_history=True):
    badge = "🤖 AI" if s["by"] == "ai" else "📊 From the data"
    st.markdown(f"#### {s['title']}  \n{badge} · {STATUS[s['status']]} · version {s['version']}"
                + (" · edited by a person" if s["edited"] else ""))
    for f in s["flags"]:
        st.warning(f, icon="🚩")
    st.markdown(s["text"])
    if s["comments"]:
        st.caption("Requested changes: " + " · ".join(f"{c['user']}: “{c['text']}”" for c in s["comments"]))
    if show_history and len(s["history"]) > 1:
        with st.expander(f"History ({len(s['history'])} versions)"):
            for h in s["history"]:
                st.markdown(f"**v{h['version']}** by {h['by']}")
                st.text(h["text"])


# ---------------------------------------------------------------- review

if current == "review":
    st.info("Decide each section, then press **Submit review**. Sections you leave on *Decide later* stay pending.",
            icon="👀")
    with st.form("review"):
        decisions = {}
        for k, _, _ in SECTIONS:
            s = secs[k]
            with st.container(border=True):
                section_view(s)
                if s["status"] in ("approved", "rejected"):
                    continue
                opts = [a for a in ACTIONS if not (s["by"] == "system" and a == "request_changes")]
                action = st.radio("Decision", opts, format_func=ACTIONS.get, horizontal=True, key=f"act_{k}_{s['version']}")
                text = st.text_area("Edited text (for Edit and approve)", s["text"], key=f"txt_{k}_{s['version']}", height=140)
                comment = st.text_input("Comment / what to change / reason", key=f"cmt_{k}_{s['version']}")
                ack = True
                if s["flags"]:
                    ack = st.checkbox("I've checked the flags above", key=f"ack_{k}_{s['version']}")
                decisions[k] = {"action": action, "text": text, "comment": comment, "ack": ack}
        submitted = st.form_submit_button("Submit review", type="primary")
    if submitted:
        unacked = [secs[k]["title"] for k, d in decisions.items() if d["action"] in ("approve", "edit") and not d["ack"]]
        if unacked:
            st.error("Tick “I've checked the flags” before approving: " + ", ".join(unacked))
            st.stop()
        try:
            with st.spinner("Saving decisions (the AI revises any sections you sent back)…"):
                submit_review(graph, rid, {"user": user, "decisions": decisions})
        except ReviewError as e:
            st.error(str(e))
            st.stop()
        st.rerun()

# ---------------------------------------------------------------- sign-off

elif current == "signoff":
    so = values.get("signoff") or {}
    st.success("Every section is decided. The report needs a reviewer's and then a different approver's sign-off.", icon="🖊️")
    with st.container(border=True):
        st.markdown(to_markdown(values))
    left, right = st.columns(2)
    with left:
        role = "approver" if "reviewer" in so else "reviewer"
        st.markdown(f"**Signed:** reviewer {so['reviewer']['name'] if 'reviewer' in so else '—'} · approver —")
        if st.button(f"Sign as {role} ({user or 'enter your name'})", type="primary"):
            try:
                submit_signoff(graph, rid, {"user": user, "role": role})
            except ReviewError as e:
                st.error(str(e))
                st.stop()
            st.rerun()
    with right:
        back = st.multiselect("Send sections back for review", [k for k, _, _ in SECTIONS],
                              format_func=lambda k: secs[k]["title"])
        why = st.text_input("Why")
        if st.button("Send back"):
            try:
                submit_signoff(graph, rid, {"user": user, "role": "approver", "action": "reopen", "sections": back,
                                            "comment": why})
            except ReviewError as e:
                st.error(str(e))
                st.stop()
            st.rerun()

# ---------------------------------------------------------------- done

else:
    so = values["signoff"]
    st.success(f"Signed off by {so['reviewer']['name']} (reviewer) and {so['approver']['name']} (approver). "
               "Only approved sections are in the report.", icon="✅")
    with st.container(border=True):
        st.markdown(to_markdown(values))
    d1, d2, d3 = st.columns(3)
    name = f"QA_report_{ctx.get('project', 'report').replace(' ', '_')}_{ctx.get('release', '')}"
    d1.download_button("⬇️ Word (.docx)", to_docx(values), f"{name}.docx",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document", type="primary")
    d2.download_button("⬇️ Markdown", to_markdown(values), f"{name}.md", "text/markdown")
    d3.download_button("⬇️ Audit trail", audit_markdown(values), f"{name}_audit.md", "text/markdown")

with st.expander(f"🧾 Audit trail ({len(values['audit'])} events)"):
    st.dataframe(pd.DataFrame(values["audit"]), hide_index=True, width="stretch")
