"""The review workflow as a LangGraph graph with human-in-the-loop interrupts.

    draft ──▶ review ◀─────────┐
                │  (interrupt)  │
                ├─ changes requested ──▶ revise (AI rewrites only those sections)
                ├─ some still pending ─▶ review
                └─ all decided ────────▶ signoff (interrupt: reviewer, then a different approver)
                                           ├─ approver reopens sections ─▶ review
                                           └─ both signed ─▶ END (report can be exported)

State is checkpointed (SQLite), so a review survives a page reload and can be resumed by its id.
"""

from __future__ import annotations

import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .facts import results_text
from .writer import SECTIONS, TITLES, check_section


class ReviewState(TypedDict, total=False):
    facts: dict
    context: dict
    decision: str
    sections: dict
    audit: list
    signoff: dict
    final: bool


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _event(user, role, action, section="", detail="") -> dict:
    return {"time": _now(), "user": user, "role": role, "action": action, "section": section, "detail": detail}


class ReviewError(ValueError):
    pass


def build_graph(writer, checkpointer):
    def draft(state: ReviewState):
        facts, ctx = state["facts"], state["context"]
        out = writer.draft(facts, ctx)
        decision = out.get("decision", "")
        sections = {}
        for key, title, by in SECTIONS:
            text = results_text(facts) if by == "system" else out[key].strip()
            sections[key] = {"key": key, "title": title, "by": by, "text": text, "original": text, "status": "pending",
                             "version": 1, "comments": [], "history": [{"version": 1, "by": by, "text": text}],
                             "flags": [] if by == "system" else check_section(key, text, facts, ctx, decision),
                             "edited": False}
        return {"sections": sections, "decision": decision, "signoff": {},
                "audit": [_event("AI", "writer", "drafted report", detail=f"decision: {decision}")]}

    def review(state: ReviewState):
        answer = interrupt({"stage": "review"})  # validated by submit_review before it gets here
        user = (answer.get("user") or "").strip() or "unknown"
        sections = {k: dict(v) for k, v in state["sections"].items()}
        audit = list(state["audit"])
        for key, d in (answer.get("decisions") or {}).items():
            s = sections.get(key)
            action = d.get("action", "keep")
            if not s or action == "keep" or s["status"] in {"approved", "rejected"}:
                continue
            comment = (d.get("comment") or "").strip()
            if action == "approve":
                s["status"] = "approved"
                note = f"despite {len(s['flags'])} flag(s)" if s["flags"] else ""
                audit.append(_event(user, "reviewer", "approved", key, note))
            elif action == "edit":
                new = (d.get("text") or "").strip()
                if new and new != s["text"]:
                    s["text"], s["edited"], s["version"] = new, True, s["version"] + 1
                    s["history"] = s["history"] + [{"version": s["version"], "by": user, "text": new}]
                    s["flags"] = [] if s["by"] == "system" else check_section(key, new, state["facts"], state["context"],
                                                                              state.get("decision", ""))
                s["status"] = "approved"
                audit.append(_event(user, "reviewer", "edited and approved", key, comment))
            elif action == "reject":
                s["status"] = "rejected"
                audit.append(_event(user, "reviewer", "rejected", key, comment or "no reason given"))
            elif action == "request_changes" and comment and s["by"] != "system":
                s["status"] = "changes_requested"
                s["comments"] = s["comments"] + [{"user": user, "time": _now(), "text": comment}]
                audit.append(_event(user, "reviewer", "requested changes", key, comment))
            sections[key] = s
        return {"sections": sections, "audit": audit}

    def after_review(state: ReviewState):
        statuses = [s["status"] for s in state["sections"].values()]
        if "changes_requested" in statuses:
            return "revise"
        if "pending" in statuses:
            return "review"
        return "signoff"

    def revise(state: ReviewState):
        sections = {k: dict(v) for k, v in state["sections"].items()}
        audit = list(state["audit"])
        for key, s in sections.items():
            if s["status"] != "changes_requested":
                continue
            comment = s["comments"][-1]["text"]
            new = writer.revise(key, s["text"], comment, state["facts"], state["context"])
            if key == "recommendation":
                for d in ("No-go", "Go with conditions", "Go"):
                    if new.lower().startswith(d.lower()):
                        state = {**state, "decision": d}
                        break
            s.update(text=new, status="pending", version=s["version"] + 1,
                     history=s["history"] + [{"version": s["version"] + 1, "by": "AI", "text": new}],
                     flags=check_section(key, new, state["facts"], state["context"], state.get("decision", "")))
            audit.append(_event("AI", "writer", "revised", key, f"after: {comment[:120]}"))
        return {"sections": sections, "audit": audit, "decision": state.get("decision", "")}

    def signoff(state: ReviewState):
        answer = interrupt({"stage": "signoff"})  # validated by submit_signoff
        user, role, action = (answer.get("user") or "").strip(), answer.get("role"), answer.get("action", "sign")
        so, audit = dict(state.get("signoff") or {}), list(state["audit"])
        sections = {k: dict(v) for k, v in state["sections"].items()}
        if action == "reopen":
            keys = [k for k in answer.get("sections", []) if k in sections]
            for k in keys:
                sections[k]["status"] = "pending"
            audit.append(_event(user, role or "approver", "reopened for review", ", ".join(keys), answer.get("comment", "")))
            return {"sections": sections, "signoff": {}, "audit": audit, "final": False}
        so[role] = {"name": user, "time": _now()}
        audit.append(_event(user, role, "signed off"))
        return {"signoff": so, "audit": audit, "final": "reviewer" in so and "approver" in so}

    def after_signoff(state: ReviewState):
        if state.get("final"):
            return END
        if any(s["status"] == "pending" for s in state["sections"].values()):
            return "review"
        return "signoff"

    g = StateGraph(ReviewState)
    g.add_node("draft", draft)
    g.add_node("review", review)
    g.add_node("revise", revise)
    g.add_node("signoff", signoff)
    g.add_edge(START, "draft")
    g.add_edge("draft", "review")
    g.add_conditional_edges("review", after_review, ["revise", "review", "signoff"])
    g.add_edge("revise", "review")
    g.add_conditional_edges("signoff", after_signoff, ["review", "signoff", END])
    return g.compile(checkpointer=checkpointer)


# ------------------------------------------------------------- the API the UI calls
# Answers are validated BEFORE resuming the graph: an exception inside an interrupted node would make
# LangGraph replay the same rejected answer on every later resume.

def _cfg(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def start_review(graph, thread_id: str, facts: dict, context: dict) -> None:
    graph.invoke({"facts": facts, "context": context}, _cfg(thread_id))


def validate_review(values: dict, answer: dict) -> list[str]:
    errs = []
    if not (answer.get("user") or "").strip():
        errs.append("Enter your name before submitting a review.")
    acted = False
    for key, d in (answer.get("decisions") or {}).items():
        s = values["sections"].get(key)
        action = d.get("action", "keep")
        if not s or action == "keep":
            continue
        acted = True
        if action not in {"approve", "edit", "reject", "request_changes"}:
            errs.append(f"Unknown action {action!r}.")
        if action == "request_changes" and not (d.get("comment") or "").strip():
            errs.append(f"Say what should change in \"{TITLES[key]}\".")
        if action == "request_changes" and s["by"] == "system":
            errs.append("The Test results section comes from the data; edit it instead of asking the AI.")
        if action == "edit" and not (d.get("text") or "").strip():
            errs.append(f"The edited text for \"{TITLES[key]}\" is empty.")
    if not acted and not errs:
        errs.append("Choose an action for at least one section.")
    return errs


def submit_review(graph, thread_id: str, answer: dict) -> None:
    st, values = stage(graph, thread_id)
    if st != "review":
        raise ReviewError(f"This report is in the {st} stage, not review.")
    errs = validate_review(values, answer)
    if errs:
        raise ReviewError(" ".join(errs))
    graph.invoke(Command(resume=answer), _cfg(thread_id))


def validate_signoff(values: dict, answer: dict) -> list[str]:
    user, role, action = (answer.get("user") or "").strip(), answer.get("role"), answer.get("action", "sign")
    so = values.get("signoff") or {}
    if not user:
        return ["Enter your name to sign."]
    if action == "reopen":
        return [] if answer.get("sections") else ["Choose the section(s) to send back."]
    if not any(s["status"] == "approved" for s in values["sections"].values()):
        return ["Nothing is approved, so there is nothing to sign."]
    if role == "reviewer":
        return ["The reviewer has already signed."] if "reviewer" in so else []
    if role == "approver":
        if "reviewer" not in so:
            return ["The reviewer signs first."]
        if user.lower() == so["reviewer"]["name"].lower():
            return ["Four-eyes rule: the approver must be a different person from the reviewer."]
        return []
    return ["Choose reviewer or approver."]


def submit_signoff(graph, thread_id: str, answer: dict) -> None:
    st, values = stage(graph, thread_id)
    if st != "signoff":
        raise ReviewError(f"This report is in the {st} stage, not sign-off.")
    errs = validate_signoff(values, answer)
    if errs:
        raise ReviewError(" ".join(errs))
    graph.invoke(Command(resume=answer), _cfg(thread_id))


def stage(graph, thread_id: str) -> tuple[str, dict]:
    """Where a review stands: 'review', 'signoff', 'done' or 'new', plus its state values."""
    snap = graph.get_state({"configurable": {"thread_id": thread_id}})
    if not snap.values:
        return "new", {}
    if snap.interrupts:
        return snap.interrupts[0].value.get("stage", "review"), snap.values
    return ("done" if snap.values.get("final") else "review"), snap.values


def metrics(values: dict) -> dict:
    ai = [s for s in values.get("sections", {}).values() if s["by"] == "ai"]
    decided = [s for s in ai if s["status"] in {"approved", "rejected"}]
    as_is = [s for s in ai if s["status"] == "approved" and not s["edited"] and s["version"] == 1]
    revised = [s for s in ai if any(h["by"] == "AI" for h in s["history"][1:])]
    return {
        "ai_sections": len(ai), "decided": len(decided), "accepted_as_is": len(as_is),
        "edited_by_human": sum(s["edited"] for s in ai), "revised_by_ai": len(revised),
        "rejected": sum(s["status"] == "rejected" for s in ai),
        "acceptance_rate": round(100 * len(as_is) / len(ai)) if ai else 0,
        "flags_open": sum(len(s["flags"]) for s in ai if s["status"] not in {"approved", "rejected"}),
    }
