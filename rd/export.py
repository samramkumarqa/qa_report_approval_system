"""Export the signed-off report: approved sections only, with the sign-off block and the audit trail."""

from __future__ import annotations

import io
import re

from .writer import SECTIONS


def approved_sections(values: dict) -> list[dict]:
    secs = values.get("sections", {})
    return [secs[k] for k, _, _ in SECTIONS if k in secs and secs[k]["status"] == "approved"]


def to_markdown(values: dict) -> str:
    ctx, so = values.get("context", {}), values.get("signoff", {})
    out = [f"# QA status report: {ctx.get('project', '')} {ctx.get('release', '')}".strip(),
           f"Environment: {ctx.get('environment', '-')} · Test period: {ctx.get('period', '-')}", ""]
    for s in approved_sections(values):
        out += [f"## {s['title']}", s["text"], ""]
    out += ["## Sign-off"]
    for role in ("reviewer", "approver"):
        if role in so:
            out.append(f"- {role.capitalize()}: {so[role]['name']} ({so[role]['time']})")
    return "\n".join(out).strip() + "\n"


def audit_markdown(values: dict) -> str:
    rows = ["| Time | Who | Role | Action | Section | Detail |", "|---|---|---|---|---|---|"]
    for e in values.get("audit", []):
        rows.append(f"| {e['time']} | {e['user']} | {e['role']} | {e['action']} | {e['section']} | "
                    f"{e['detail'].replace('|', '/')} |")
    return "\n".join(rows) + "\n"


def to_docx(values: dict) -> bytes:
    from docx import Document

    ctx, so = values.get("context", {}), values.get("signoff", {})
    doc = Document()
    doc.add_heading(f"QA status report: {ctx.get('project', '')} {ctx.get('release', '')}".strip(), 0)
    doc.add_paragraph(f"Environment: {ctx.get('environment', '-')} · Test period: {ctx.get('period', '-')}")
    for s in approved_sections(values):
        doc.add_heading(s["title"], 1)
        for line in s["text"].splitlines():
            line = line.rstrip()
            if not line:
                continue
            m = re.match(r"^\s*[-*•]\s+(.*)", line)
            if m:
                doc.add_paragraph(m.group(1), style="List Bullet")
            else:
                doc.add_paragraph(line)
    doc.add_heading("Sign-off", 1)
    for role in ("reviewer", "approver"):
        if role in so:
            doc.add_paragraph(f"{role.capitalize()}: {so[role]['name']} ({so[role]['time']})")
    doc.add_heading("Audit trail", 1)
    t = doc.add_table(rows=1, cols=5)
    for c, h in zip(t.rows[0].cells, ["Time", "Who", "Action", "Section", "Detail"]):
        c.text = h
    for e in values.get("audit", []):
        cells = t.add_row().cells
        for c, v in zip(cells, [e["time"], f"{e['user']} ({e['role']})", e["action"], e["section"], e["detail"]]):
            c.text = v
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
