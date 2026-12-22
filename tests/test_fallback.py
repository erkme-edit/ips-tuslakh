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


CASES = [("/analyze", {"text": "5 жилийн дараа байр авна."}, extract, "analyze"),
         ("/ask", {"question": "Хадгаламжийн даатгал хэдэн төгрөг хүртэл вэ?"}, rag, "ask")]
UNKNOWN = [ValueError("эвдэрсэн JSON"), httpx.RemoteProtocolError("disconnected"),
           errors.ServerError(502, {"error": {"code": 502, "status": "BAD_GATEWAY", "message": "bad gateway"}})]


@pytest.mark.parametrize("err", UNKNOWN, ids=["json", "disconnect", "502"])
@pytest.mark.parametrize("url,body,mod,fn", CASES, ids=["analyze", "ask"])
def test_unknown_error_retried_once_then_fallback(monkeypatch, url, body, mod, fn, err):
    calls = []

    def f(*a, **kw):
        calls.append(1)
        raise err
    monkeypatch.setattr(mod, fn, f)
    monkeypatch.setattr(rag, "embed", raiser(err))
    r = client.post(url, json=body)
    assert r.status_code == 200 and r.json()["demo"] is True and len(calls) == 2


def test_second_try_gives_real_answer(monkeypatch):
    calls = []

    def f(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("эвдэрсэн JSON")
        return {"үр_дүн": {}, "нуусан_мэдээлэл": 0}
    monkeypatch.setattr(extract, "analyze", f)
    r = client.post("/analyze", json={"text": "байр авна"})
    assert r.status_code == 200 and r.json()["demo"] is False and len(calls) == 2


def test_error_message_text_not_logged(monkeypatch, caplog):
    monkeypatch.setattr(extract, "analyze", raiser(ValueError("НУУЦ текст")))
    client.post("/analyze", json={"text": "байр авна"})
    assert "ValueError" in caplog.text and "НУУЦ" not in caplog.text
