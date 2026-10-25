import json

import httpx
from groq import Groq
from streamlit.testing.v1 import AppTest

from conftest import CTX, ROOT
from fakes import FakeWriter
from rd.writer import GroqWriter


def test_real_groq_sdk_request(facts):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        content = {"summary": "s", "issues": "- i", "risks": "- r", "recommendation": "No-go: x", "decision": "No-go"} \
            if body["response_format"]["json_schema"]["name"] == "qa_report" else {"text": "revised"}
        return httpx.Response(200, json={"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                                         "choices": [{"index": 0, "finish_reason": "stop", "message": {
                                             "role": "assistant", "content": json.dumps(content)}}],
                                         "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    w = GroqWriter("k", client=Groq(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handler))))
    assert w.draft(facts, CTX)["decision"] == "No-go"
    assert w.revise("risks", "- r", "add Safari", facts, CTX) == "revised"
    first = seen[0]
    assert first["model"] == "openai/gpt-oss-120b" and first["response_format"]["json_schema"]["strict"] is True
    assert '"pass_rate": 52.3' in first["messages"][1]["content"]
    assert "add Safari" in seen[1]["messages"][1]["content"] and "Risks" in seen[1]["messages"][1]["content"]


def test_app_end_to_end(monkeypatch, tmp_path):
    import rd.writer
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_value")
    monkeypatch.setenv("RD_DB", str(tmp_path / "r.db"))
    monkeypatch.setattr(rd.writer, "GroqWriter", lambda key, model: FakeWriter())
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception
    next(s for s in at.selectbox if s.label == "…or a sample").select("Test results CSV (15 tests)").run()
    next(b for b in at.button if b.label.startswith("✍️ Draft")).click().run()
    assert not at.exception, at.exception
    rid = at.query_params["review"]
    assert {m.label: m.value for m in at.metric}["Stage"] == "Review"
    at.text_input(key="user_name").input("Priya")
    for r in at.radio:
        r.set_value("approve")
    for c in at.checkbox:
        c.check()
    next(b for b in at.button if b.label == "Submit review").click().run()
    assert not at.exception, at.exception
    assert {m.label: m.value for m in at.metric}["Stage"] == "Sign-off"
    next(b for b in at.button if b.label.startswith("Sign as reviewer")).click().run()
    at.text_input(key="user_name").input("Arun").run()
    next(b for b in at.button if b.label.startswith("Sign as approver")).click().run()
    assert {m.label: m.value for m in at.metric}["Stage"] == "Signed off"
    labels = [b.proto.label for b in at.get("download_button")]
    assert labels == ["⬇️ Word (.docx)", "⬇️ Markdown", "⬇️ Audit trail"]
    texts = " ".join(str(getattr(e, "value", "")) for k in ("markdown", "success", "caption", "warning", "info")
                     for e in getattr(at, k))
    assert "gsk_secret_value" not in texts and rid
