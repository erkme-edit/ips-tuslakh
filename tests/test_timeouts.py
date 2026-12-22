"""Gemini гацсан үед хэрэглэгч үүрд хүлээхгүй: хугацаа хэтэрвэл нөөц хариу ирнэ."""
import time

import pytest
from fastapi.testclient import TestClient

import config
import extract
import rag
import risk
import server
import timeouts

client = TestClient(server.app)


@pytest.fixture(autouse=True)
def live(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)


def slow(*a, **k):
    time.sleep(1.5)
    return {}


@pytest.mark.parametrize("url,body,mod,fn,setting", [
    ("/analyze", {"text": "10 жилийн дараа байр авна"}, extract, "analyze", "ANALYZE_TIMEOUT_S"),
    ("/ask", {"question": "Бонд гэж юу вэ?"}, rag, "ask", "ASK_TIMEOUT_S"),
])
def test_slow_gemini_falls_back(monkeypatch, url, body, mod, fn, setting):
    monkeypatch.setattr(config, setting, 0.2)
    monkeypatch.setattr(mod, fn, slow)
    monkeypatch.setattr(rag, "embed", lambda *a, **k: pytest.fail("timeout-ын дараа embedding дахин дуудсан"))
    t = time.monotonic()
    r = client.post(url, json=body)
    assert time.monotonic() - t < 1.3
    assert r.status_code == 200 and r.json()["demo"] is True
    assert "timeout" in r.json()["demo_шалтгаан"]


def test_http_client_timeout_is_recognised(monkeypatch):
    class ReadTimeout(Exception):  # httpx.ReadTimeout-той ижил нэр
        pass

    def boom(*a, **k):
        raise ReadTimeout("read")
    monkeypatch.setattr(extract, "analyze", boom)
    assert client.post("/analyze", json={"text": "байр авна"}).json()["demo"] is True


def test_local_timeout_gives_504(monkeypatch):
    monkeypatch.setattr(config, "LOCAL_TIMEOUT_S", 0.1)
    monkeypatch.setattr(risk, "score", slow)
    body = {"нас": 30, "сарын_орлого": 1, "нийт_өр": 0, "нөөц_мөнгө": 0, "цэвэр_хөрөнгө": 0, "байртай": False,
            "хүүхдийн_тоо": 0, "гэрлэсэн": False, "боловсрол": "Бүрэн дунд"}
    r = client.post("/risk-score", json=body)
    assert r.status_code == 504 and "дахин оролдоно" in r.json()["detail"]


def test_other_errors_are_not_timeouts():
    assert not timeouts.is_timeout(ValueError("x"))
    assert timeouts.is_timeout(timeouts.DeadlineExceeded())


def test_limits_fit_inside_browser_timeout():
    js = (config.PUBLIC_DIR / "app.js").read_text(encoding="utf-8")
    browser_s = int(js.split("CLIENT_TIMEOUT_MS = ")[1].split(";")[0].replace("_", "")) / 1000
    assert max(config.ANALYZE_TIMEOUT_S, config.ASK_TIMEOUT_S) + config.LOCAL_TIMEOUT_S < browser_s
