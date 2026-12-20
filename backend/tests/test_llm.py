import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import Settings
from app.services.llm import MockLLMProvider, OpenAICompatibleProvider, get_provider


class FakeHandler(BaseHTTPRequestHandler):
    mode = "text"
    requests: list[dict] = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        FakeHandler.requests.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "body": body,
            }
        )

        if FakeHandler.mode == "error":
            self.send_response(500)
            self.end_headers()
            return

        if FakeHandler.mode == "json":
            content = "```json\n{\"fields\": {\"night_awakenings\": 3}}\n```"
        else:
            content = "好的，今天先喝几口温水。"

        payload = {"choices": [{"message": {"content": content}}]}
        data = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture()
def fake_llm():
    FakeHandler.mode = "text"
    FakeHandler.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    yield base_url, server
    server.shutdown()


def test_provider_text_and_json(fake_llm):
    base_url, _ = fake_llm
    provider = OpenAICompatibleProvider(
        base_url=base_url, api_key="test-key", model="fake-model", timeout=3
    )
    assert provider.complete_text("sys", "hi") == "好的，今天先喝几口温水。"
    assert provider.last_latency_ms is not None

    FakeHandler.mode = "json"
    data = provider.complete_json("sys", "extract")
    assert data == {"fields": {"night_awakenings": 3}}

    first = FakeHandler.requests[0]
    assert first["path"] == "/v1/chat/completions"
    assert first["auth"] == "Bearer test-key"


def test_provider_returns_none_on_error(fake_llm):
    base_url, _ = fake_llm
    FakeHandler.mode = "error"
    provider = OpenAICompatibleProvider(
        base_url=base_url, api_key="k", model="m", timeout=3, max_retries=0
    )
    assert provider.complete_text("s", "u") is None
    assert provider.last_error


def test_get_provider_mock_without_key():
    settings = Settings(_env_file=None, llm_provider="openai_compatible")
    assert isinstance(get_provider(settings), MockLLMProvider)


def _enable_real_llm(monkeypatch, base_url):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_BASE_URL", base_url)
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "fake-model")
    from app.config import get_settings

    get_settings.cache_clear()


def test_api_turn_uses_real_llm(client, monkeypatch, fake_llm):
    base_url, _ = fake_llm
    _enable_real_llm(monkeypatch, base_url)
    FakeHandler.mode = "text"

    pid = client.post("/api/v1/participants/anonymous", json={}).json()["data"]["id"]
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "昨晚热醒三次，今天很累"},
    )
    data = r.json()["data"]
    assert data["mock"] is False
    assert data["needs_confirmation"] is True
    assert data["extracted"]["fields"]["night_awakenings"] == 3

    r2 = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={
            "session_id": data["session_id"],
            "text": "对",
            "confirm_symptoms": data["extracted"]["fields"],
        },
    )
    proposed = r2.json()["data"]
    assert proposed["mock"] is False
    assert proposed["message"] == "好的，今天先喝几口温水。"
    assert proposed["options"]


def test_llm_extraction_fills_gap(client, monkeypatch, fake_llm):
    base_url, _ = fake_llm
    _enable_real_llm(monkeypatch, base_url)
    FakeHandler.mode = "json"

    pid = client.post("/api/v1/participants/anonymous", json={}).json()["data"]["id"]
    r = client.post(
        f"/api/v1/participants/{pid}/agent/turn",
        json={"text": "昨晚翻身很多次"},
    )
    data = r.json()["data"]
    assert data["needs_confirmation"] is True
    assert data["extracted"]["fields"]["night_awakenings"] == 3
