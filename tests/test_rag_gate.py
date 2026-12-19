"""/ask: хайлтын оноо босгоос доош бол Gemini-ийн хариулт үүсгэх хүсэлт явахгүй."""
import json

import numpy as np
import pytest

import demo
import rag


class FakeClient:
    """generate_content дуудагдсан эсэхийг тоолно (сүлжээнд гарахгүй)."""
    calls = 0

    class models:
        @staticmethod
        def generate_content(**kw):
            FakeClient.calls += 1
            return type("R", (), {"text": json.dumps({"хариулт": "тест хариулт", "ашигласан": [1]})})()


@pytest.fixture
def index_vec():
    got = rag.collection().get(limit=1, include=["embeddings"])
    if not len(got["embeddings"]):
        pytest.skip("индекс хоосон")
    return np.asarray(got["embeddings"][0], dtype=float)


@pytest.fixture(autouse=True)
def no_gemini(monkeypatch):
    FakeClient.calls = 0
    monkeypatch.setattr(rag, "client", lambda attempts=None: FakeClient)


def unrelated(vec):
    """Индексийн векторт бараг перпендикуляр санамсаргүй вектор → оноо ≈ 0."""
    r = np.random.default_rng(0).standard_normal(len(vec))
    return list(r - (r @ vec) / (vec @ vec) * vec)


def test_low_score_skips_llm(monkeypatch, index_vec):
    monkeypatch.setattr(rag, "embed", lambda t, task, attempts=None: [unrelated(index_vec)])
    r = rag.ask("Биткойны үнэ хэд вэ?")
    assert r["хариулт"] == rag.NOT_FOUND and r["олдсон"] is False and r["босгоос_доош"] is True
    assert r["хайлтын_хэсгүүд"][0]["оноо"] < rag.SIM_MIN
    assert FakeClient.calls == 0  # хариулт үүсгэх квот зарцуулаагүй


def test_high_score_calls_llm(monkeypatch, index_vec):
    monkeypatch.setattr(rag, "embed", lambda t, task, attempts=None: [list(index_vec)])
    r = rag.ask("Индекс доторх хэсэгтэй яг ижил асуулт")
    assert FakeClient.calls == 1 and r["олдсон"] is True


def test_demo_uses_same_threshold(monkeypatch, index_vec):
    monkeypatch.setattr(rag, "embed", lambda t, task, attempts=None: [unrelated(index_vec)])
    r = demo.ask("Биткойны үнэ хэд вэ?", "тест")
    assert r["хариулт"] == rag.NOT_FOUND and r["олдсон"] is False
    assert FakeClient.calls == 0
