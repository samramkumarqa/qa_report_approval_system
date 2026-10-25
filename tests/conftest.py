import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
CTX = {"project": "Swag Labs", "release": "2.5", "environment": "Staging", "period": "21-23 Oct 2026"}


@pytest.fixture
def facts():
    from rd.facts import load_facts
    p = ROOT / "samples" / "failure-analysis.json"
    return load_facts(p.name, p.read_bytes())


@pytest.fixture
def graph():
    from langgraph.checkpoint.sqlite import SqliteSaver
    from fakes import FakeWriter
    from rd.graph import build_graph
    w = FakeWriter()
    g = build_graph(w, SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False)))
    g.writer = w
    return g
