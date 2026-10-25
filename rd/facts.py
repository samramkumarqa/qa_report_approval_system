"""Facts come from the data, never from the AI: totals, pass rate, issues, flaky tests.

Inputs: the Test Failure Analyzer's JSON (failure-analysis.json) or a test-results CSV
(columns: test, status; optional: module, error, defect, severity).
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter


class InputError(ValueError):
    pass


def load_facts(name: str, data: bytes) -> dict:
    text = data.decode("utf-8-sig", errors="replace").strip()
    if not text:
        raise InputError(f"{name} is empty.")
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            raise InputError(f"{name} isn't valid JSON: {e}") from e
        if "totals" in obj and "groups" in obj:
            return _from_analyzer(obj)
        raise InputError(f"{name} isn't a Test Failure Analyzer report (needs 'totals' and 'groups').")
    return _from_csv(text, name)


def _pct(passed: int, total: int) -> float:
    return round(100 * passed / total, 1) if total else 0.0


def _from_analyzer(obj: dict) -> dict:
    t = obj["totals"]
    executed = t.get("tests", 0) - t.get("skipped", 0)
    issues = []
    for g in obj["groups"][:15]:
        issues.append({"id": f"G{g['id']}", "title": g.get("summary", ""), "category": g.get("category", ""),
                       "status": g.get("status", ""), "tests_affected": len(g.get("tests", [])),
                       "failures": g.get("failures", 0), "next_step": g.get("next_step", ""), "severity": "",
                       "defect": ""})
    return {
        "source": "Test Failure Analyzer",
        "runs": len(obj.get("trend", [])) or 1,
        "totals": {"tests": t.get("tests", 0), "passed": t.get("passed", 0), "failed": t.get("failed", 0),
                   "skipped": t.get("skipped", 0), "blocked": 0, "pass_rate": _pct(t.get("passed", 0), executed)},
        "by_category": obj.get("by_category", {}),
        "issues": issues,
        "open_issues": sum(1 for i in issues if i["status"] != "Fixed"),
        "flaky": [f["test"] for f in obj.get("flaky_tests", [])],
        "trend": [{"run": r["run"], "pass_rate": r["pass_rate"], "failed": r["failed"]} for r in obj.get("trend", [])],
    }


def _from_csv(text: str, name: str) -> dict:
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise InputError(f"{name} has no rows.")
    cols = {c.strip().lower(): c for c in rows[0] if c}
    if "test" not in cols or "status" not in cols:
        raise InputError(f"{name} needs 'test' and 'status' columns (optional: module, error, defect, severity).")
    get = lambda r, c: (r.get(cols[c]) or "").strip() if c in cols else ""
    status = Counter(get(r, "status").lower() for r in rows)
    passed, failed = status.get("passed", 0) + status.get("pass", 0), status.get("failed", 0) + status.get("fail", 0)
    blocked, skipped = status.get("blocked", 0), status.get("skipped", 0) + status.get("not run", 0)
    issues = []
    for r in rows:
        st = get(r, "status").lower()
        if st in {"failed", "fail", "blocked"}:
            issues.append({"id": get(r, "defect") or f"T{len(issues) + 1}", "title": get(r, "error") or get(r, "test"),
                           "category": "Blocked" if st == "blocked" else "Failure", "status": "Open",
                           "tests_affected": 1, "failures": 1, "next_step": "", "severity": get(r, "severity"),
                           "defect": get(r, "defect"), "test": get(r, "test"), "module": get(r, "module")})
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "": 4}
    issues.sort(key=lambda i: sev_order.get(i["severity"].lower(), 4))
    executed = len(rows) - skipped
    return {
        "source": "Test results CSV", "runs": 1,
        "totals": {"tests": len(rows), "passed": passed, "failed": failed, "skipped": skipped, "blocked": blocked,
                   "pass_rate": _pct(passed, executed)},
        "by_category": dict(Counter(get(r, "module") or "Other" for r in rows
                                    if get(r, "status").lower() in {"failed", "fail", "blocked"})),
        "issues": issues[:15], "open_issues": len(issues), "flaky": [], "trend": [],
    }


def results_text(facts: dict) -> str:
    """The 'Test results' section is written by the system from the data, so its numbers are exact."""
    t = facts["totals"]
    lines = [f"- Tests: {t['tests']} ({t['passed']} passed, {t['failed']} failed"
             + (f", {t['blocked']} blocked" if t.get("blocked") else "") + f", {t['skipped']} skipped)",
             f"- Pass rate of executed tests: {t['pass_rate']}%"]
    if facts.get("runs", 1) > 1:
        lines.append(f"- Runs analysed: {facts['runs']}")
    if facts.get("by_category"):
        lines.append("- Failures by " + ("root cause" if facts["source"] == "Test Failure Analyzer" else "module") + ": "
                     + ", ".join(f"{k} {v}" for k, v in facts["by_category"].items()))
    if facts.get("flaky"):
        lines.append(f"- Flaky tests: {len(facts['flaky'])} ({'; '.join(facts['flaky'][:3])})")
    if facts.get("trend"):
        lines.append("- Pass rate by run: " + ", ".join(f"{r['run']} {r['pass_rate']}%" for r in facts["trend"]))
    return "\n".join(lines)
