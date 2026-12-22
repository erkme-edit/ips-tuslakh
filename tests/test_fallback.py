"""Gemini түр алдаа (429/503/хугацаа) өгөхөд апп алдаа биш жишээ хариу буцаана."""
import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import errors

import config
import extract
import rag
import server

client = TestClient(server.app)


def server_error(code, status):
    return errors.ServerError(code, {"error": {"code": code, "status": status, "message": "high demand"}})


TRANSIENT = [
    errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}}),
    server_error(503, "UNAVAILABLE"),
    server_error(500, "INTERNAL"),
    httpx.ReadTimeout("timed out"),
]


@pytest.fixture(autouse=True)
def live_mode(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)


def raiser(err):
    def f(*a, **kw):
        raise err
    return f


@pytest.mark.parametrize("err", TRANSIENT, ids=["429", "503", "500", "timeout"])
def test_analyze_falls_back(monkeypatch, err):
    monkeypatch.setattr(extract, "analyze", raiser(err))
    r = client.post("/analyze", json={"text": "5 жилийн дараа байр авна. Эрсдэлээс айдаг."})
    assert r.status_code == 200
    d = r.json()
    assert d["demo"] is True and d["үр_дүн"]["профайл"] and d["demo_шалтгаан"]


@pytest.mark.parametrize("err", TRANSIENT, ids=["429", "503", "500", "timeout"])
def test_ask_falls_back(monkeypatch, err):
    monkeypatch.setattr(rag, "ask", raiser(err))
    monkeypatch.setattr(rag, "embed", raiser(err))  # demo-гийн embedding ч мөн унасан гэж үзнэ
    r = client.post("/ask", json={"question": "Хадгаламжийн даатгал хэдэн төгрөг хүртэл вэ?"})
    assert r.status_code == 200 and r.json()["demo"] is True


def test_real_error_not_hidden(monkeypatch):
    """400 зэрэг жинхэнэ алдааг жишээ хариугаар халхлахгүй."""
    bad = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad"}})
    monkeypatch.setattr(extract, "analyze", raiser(bad))
    assert client.post("/analyze", json={"text": "5 жилийн дараа байр авна."}).status_code == 502
