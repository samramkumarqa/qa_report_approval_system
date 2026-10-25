import pytest

from conftest import CTX, ROOT
from rd.export import approved_sections, audit_markdown, to_docx, to_markdown
from rd.facts import InputError, load_facts
from rd.graph import ReviewError, metrics, stage, start_review, submit_review, submit_signoff
from rd.writer import check_section


def test_facts_from_both_inputs(facts):
    assert facts["totals"] == {"tests": 44, "passed": 23, "failed": 21, "skipped": 0, "blocked": 0, "pass_rate": 52.3}
    assert facts["open_issues"] == 7 and facts["issues"][0]["status"] == "Fixed"
    csv = load_facts("r.csv", (ROOT / "samples" / "test-results.csv").read_bytes())
    assert csv["totals"] == {"tests": 15, "passed": 10, "failed": 3, "skipped": 1, "blocked": 1, "pass_rate": 71.4}
    assert csv["issues"][0]["defect"] == "SWAG-207" and csv["issues"][0]["severity"] == "High"
    with pytest.raises(InputError, match="needs 'test' and 'status'"):
        load_facts("x.csv", b"a,b\n1,2\n")


def test_checks_flag_invented_numbers_and_risky_go(facts):
    assert any("97" in f for f in check_section("summary", "Stability is 97% across 44 tests.", facts, CTX))
    assert check_section("summary", "52.3% of 44 tests passed; 21 failed.", facts, CTX) == []
    flags = check_section("recommendation", "Go: ship it.", facts, CTX, decision="Go")
    assert any("open product bug" in f for f in flags)


def test_full_review_loop_with_revision_and_four_eyes(graph, facts):
    start_review(graph, "r1", facts, CTX)
    st, v = stage(graph, "r1")
    assert st == "review" and v["sections"]["results"]["by"] == "system"
    assert v["sections"]["recommendation"]["flags"]  # "97 percent" isn't in the data

    with pytest.raises(ReviewError, match="Say what should change"):
        submit_review(graph, "r1", {"user": "Priya", "decisions": {"risks": {"action": "request_changes"}}})
    with pytest.raises(ReviewError, match="Enter your name"):
        submit_review(graph, "r1", {"user": "", "decisions": {"risks": {"action": "approve"}}})
    with pytest.raises(ReviewError, match="comes from the data"):
        submit_review(graph, "r1", {"user": "P", "decisions": {"results": {"action": "request_changes", "comment": "x"}}})

    submit_review(graph, "r1", {"user": "Priya", "decisions": {
        "summary": {"action": "approve"}, "results": {"action": "approve"},
        "issues": {"action": "edit", "text": "- Tax missing at checkout (G2)\n- TC-011 test data missing (G5)"},
        "recommendation": {"action": "request_changes", "comment": "Tax bug is critical: recommend No-go"},
        "risks": {"action": "reject", "comment": "repeats the summary"}}})
    assert graph.writer.revisions == [("recommendation", "Tax bug is critical: recommend No-go")]
    st, v = stage(graph, "r1")
    s = v["sections"]
    assert st == "review" and v["decision"] == "No-go"
    assert (s["recommendation"]["status"], s["recommendation"]["version"]) == ("pending", 2)
    assert s["recommendation"]["text"].startswith("No-go") and s["recommendation"]["flags"] == []
    assert (s["issues"]["status"], s["issues"]["edited"], s["risks"]["status"]) == ("approved", True, "rejected")

    submit_review(graph, "r1", {"user": "Priya", "decisions": {"recommendation": {"action": "approve"}}})
    assert stage(graph, "r1")[0] == "signoff"
    with pytest.raises(ReviewError, match="reviewer signs first"):
        submit_signoff(graph, "r1", {"user": "Arun", "role": "approver"})
    submit_signoff(graph, "r1", {"user": "Priya", "role": "reviewer"})
    with pytest.raises(ReviewError, match="Four-eyes"):
        submit_signoff(graph, "r1", {"user": "PRIYA", "role": "approver"})
    submit_signoff(graph, "r1", {"user": "Arun", "role": "approver"})

    st, v = stage(graph, "r1")
    assert st == "done" and v["signoff"]["approver"]["name"] == "Arun"
    assert [x["title"] for x in approved_sections(v)] == ["Executive summary", "Test results",
                                                          "Defects and open issues", "Recommendation"]
    md = to_markdown(v)
    assert "## Risks" not in md and "No-go: the tax bug" in md and "- Approver: Arun" in md
    assert metrics(v) == {"ai_sections": 4, "decided": 4, "accepted_as_is": 1, "edited_by_human": 1,
                          "revised_by_ai": 1, "rejected": 1, "acceptance_rate": 25, "flags_open": 0}
    actions = [(e["user"], e["action"]) for e in v["audit"]]
    assert actions[0] == ("AI", "drafted report") and ("AI", "revised") in actions
    assert ("Priya", "rejected") in actions and actions[-1] == ("Arun", "signed off")
    assert "requested changes" in audit_markdown(v)
    assert to_docx(v)[:2] == b"PK"


def test_approver_can_send_sections_back(graph, facts):
    start_review(graph, "r2", facts, CTX)
    submit_review(graph, "r2", {"user": "Priya", "decisions": {k: {"action": "approve"} for k in
                                                               ("summary", "results", "issues", "risks", "recommendation")}})
    submit_signoff(graph, "r2", {"user": "Priya", "role": "reviewer"})
    submit_signoff(graph, "r2", {"user": "Arun", "role": "approver", "action": "reopen", "sections": ["risks"],
                                 "comment": "add the Safari gap"})
    st, v = stage(graph, "r2")
    assert st == "review" and v["sections"]["risks"]["status"] == "pending" and v["signoff"] == {}
