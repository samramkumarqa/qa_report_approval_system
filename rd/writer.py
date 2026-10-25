"""The AI writer (Groq) and the automatic checks that flag a section for the reviewer."""

from __future__ import annotations

import json
import re

MODELS = {"openai/gpt-oss-120b": "GPT-OSS 120B (best quality)", "openai/gpt-oss-20b": "GPT-OSS 20B (faster)"}
DECISIONS = ["Go", "Go with conditions", "No-go"]

SECTIONS = [  # key, title, written by
    ("summary", "Executive summary", "ai"),
    ("results", "Test results", "system"),
    ("issues", "Defects and open issues", "ai"),
    ("risks", "Risks", "ai"),
    ("recommendation", "Recommendation", "ai"),
]
TITLES = {k: t for k, t, _ in SECTIONS}

SYSTEM = """You write QA status reports for release stakeholders (product owner, delivery manager).
Use ONLY the facts given: never invent numbers, defects, dates or names. Be specific and brief.
- summary: 3-4 sentences: overall quality, the most important problems, the decision.
- issues: bullet list ("- "), most severe first; each bullet: what fails, impact on users, status.
- risks: bullet list of release risks with why they matter (include flaky tests and untested areas if any).
- recommendation: start with the decision, then 2-4 sentences of reasons and any conditions.
- decision: Go, Go with conditions, or No-go. Open product bugs that affect money, security or a core flow
  mean No-go or Go with conditions."""

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"}, "issues": {"type": "string"}, "risks": {"type": "string"},
        "recommendation": {"type": "string"}, "decision": {"type": "string", "enum": DECISIONS},
    },
    "required": ["summary", "issues", "risks", "recommendation", "decision"],
    "additionalProperties": False,
}
REVISE_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"],
                 "additionalProperties": False}


def facts_prompt(facts: dict, context: dict) -> str:
    slim = {k: facts[k] for k in ("source", "runs", "totals", "by_category", "issues", "open_issues", "flaky", "trend")
            if k in facts}
    return ("Release context:\n" + json.dumps(context, ensure_ascii=False) +
            "\n\nFacts from the test results:\n" + json.dumps(slim, ensure_ascii=False))


class GroqWriter:
    def __init__(self, api_key: str, model: str = "openai/gpt-oss-120b", client=None):
        if client is None:
            from groq import Groq

            client = Groq(api_key=api_key, max_retries=2, timeout=90)
        self.client, self.model = client, model

    def _ask(self, user: str, schema: dict, name: str) -> dict:
        r = self.client.chat.completions.create(
            model=self.model, temperature=0.2,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            response_format={"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
        )
        return json.loads(r.choices[0].message.content)

    def draft(self, facts: dict, context: dict) -> dict:
        return self._ask(facts_prompt(facts, context) + "\n\nWrite the report sections.", DRAFT_SCHEMA, "qa_report")

    def revise(self, key: str, text: str, comment: str, facts: dict, context: dict) -> str:
        user = (facts_prompt(facts, context) + f"\n\nRevise ONLY the \"{TITLES[key]}\" section. Current text:\n"
                f"{text}\n\nReviewer's requested change:\n{comment}\n\nKeep what the reviewer didn't ask to change. "
                "Return the full revised section text.")
        return self._ask(user, REVISE_SCHEMA, "revision")["text"].strip()


# ------------------------------------------------------------- automatic checks

NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|percent)?")


def _numbers_in_facts(facts: dict, context: dict) -> set[str]:
    blob = json.dumps(facts) + " " + json.dumps(context)
    nums = set(re.findall(r"\d+(?:\.\d+)?", blob))
    t = facts["totals"]
    nums |= {str(len(facts.get("issues", []))), str(facts.get("open_issues", 0)), str(len(facts.get("flaky", [])))}
    nums |= {str(round(t["pass_rate"])), str(t["failed"] + t.get("blocked", 0))}
    return nums | {"0", "1", "2", "3", "4", "5"}  # small counts like "two issues" are fine


def check_section(key: str, text: str, facts: dict, context: dict, decision: str = "") -> list[str]:
    flags = []
    known = _numbers_in_facts(facts, context)
    unknown = sorted({m.group(1) for m in NUM.finditer(text or "") if m.group(1) not in known and
                      m.group(1).rstrip("0").rstrip(".") not in known})
    if unknown:
        flags.append("Numbers not found in the test data: " + ", ".join(unknown[:6]) + ". Check them before approving.")
    if key == "recommendation":
        open_bugs = [i for i in facts.get("issues", []) if i["status"] != "Fixed" and
                     (i.get("category") == "Product bug" or i.get("severity", "").lower() in {"critical", "high"})]
        if decision == "Go" and open_bugs:
            flags.append(f"Recommends Go with {len(open_bugs)} open product bug(s) or high-severity defect(s).")
        if not any(text.strip().lower().startswith(d.lower()) for d in DECISIONS) and decision:
            flags.append("Doesn't start with the decision (Go / Go with conditions / No-go).")
    if key == "issues":
        missing = [i["id"] for i in facts.get("issues", [])[:5]
                   if i["status"] != "Fixed" and (i.get("defect") or i["id"]).lower() not in text.lower()
                   and not _mentions(text, i["title"])]
        if missing:
            flags.append("These open issues from the data aren't mentioned: " + ", ".join(missing) + ".")
    if text and len(text.split()) > 260:
        flags.append("Long for a stakeholder report (over 260 words).")
    return flags


def _mentions(text: str, title: str) -> bool:
    words = [w for w in re.findall(r"[a-z]{5,}", title.lower())][:6]
    return bool(words) and sum(w in text.lower() for w in words) >= max(1, len(words) // 2)
