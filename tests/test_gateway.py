"""离线测试：用 httpx.MockTransport 假扮厂商，不联网、不花钱。"""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import gateway
from app.main import app

client = TestClient(app)
KEY = {"X-API-Key": "dev-only-change-me"}

GOOD = {
    "model": "deepseek-chat",
    "choices": [
        {"message": {"content": json.dumps(
            {"label": "negative", "confidence": 0.95, "reason": "反讽差评"},
            ensure_ascii=False)}}
    ],
    "usage": {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52},
}
BAD_ONCE = {
    "model": "deepseek-chat",
    "choices": [{"message": {"content": "这不是 JSON"}}],
    "usage": {"prompt_tokens": 40, "completion_tokens": 5, "total_tokens": 45},
}


def handler_factory(payloads):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        payload = payloads[min(calls["n"], len(payloads) - 1)]
        calls["n"] += 1
        return httpx.Response(200, json=payload)

    return handler


@pytest.fixture(autouse=True)
def fake_vendor(monkeypatch):
    monkeypatch.setenv("GW_DEEPSEEK_API_KEY", "test-key")
    gateway.STATS.clear()
    yield
    gateway.TRANSPORT = None


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_auth_required():
    assert client.post("/v1/classify", json={"text": "x"}).status_code == 401


def test_vendors_listed():
    r = client.get("/v1/vendors", headers=KEY)
    names = {v["name"] for v in r.json()}
    assert {"deepseek", "bailian", "glm", "kimi"} <= names


def test_classify_ok_and_stats():
    gateway.TRANSPORT = httpx.MockTransport(handler_factory([GOOD]))
    r = client.post("/v1/classify", headers=KEY,
                    json={"text": "等位三小时，菜还是凉的", "vendor": "deepseek"})
    assert r.status_code == 200
    body = r.json()
    assert body["label"] == "negative" and body["vendor"] == "deepseek"
    assert body["usage"]["total_tokens"] == 52 and body["cost_usd"] > 0
    st = client.get("/v1/stats", headers=KEY).json()
    assert st["deepseek"]["calls"] == 1 and st["deepseek"]["prompt_tokens"] == 40


def test_structured_output_retries_once():
    gateway.TRANSPORT = httpx.MockTransport(handler_factory([BAD_ONCE, GOOD]))
    r = client.post("/v1/classify", headers=KEY,
                    json={"text": "x", "vendor": "deepseek"})
    assert r.status_code == 200 and r.json()["label"] == "negative"


def test_unconfigured_vendor_502(monkeypatch):
    monkeypatch.delenv("GW_DEEPSEEK_API_KEY", raising=False)
    # bailian 没配 key
    r = client.post("/v1/classify", headers=KEY,
                    json={"text": "x", "vendor": "bailian"})
    assert r.status_code == 502 and "还没配 key" in r.json()["detail"]
