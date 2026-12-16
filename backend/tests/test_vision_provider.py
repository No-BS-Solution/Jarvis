"""Vision fallback provider switch: same JSON contract + 0.7 threshold for Gemini and Claude."""

from PIL import Image

from config import cfg
from tools import capture, vision_navigator as vn


def _setup(monkeypatch, reply, provider):
    monkeypatch.setattr(cfg, "VISION_PROVIDER", provider)
    calls = []

    async def fake(prompt, img_bytes):
        calls.append(provider)
        return reply
    monkeypatch.setattr(vn, "_ask_claude" if provider == "claude" else "_ask_gemini", fake)
    monkeypatch.setattr(vn, "capture_screen", lambda: __import__("numpy").zeros((720, 1280, 3), "uint8"))
    monkeypatch.setattr(vn, "get_screen_scale", lambda: 1.0)
    clicks = []
    monkeypatch.setattr(vn, "human_click", lambda x, y: clicks.append((x, y)))
    return calls, clicks


async def test_claude_provider_clicks_when_confident(monkeypatch):
    reply = 'Here you go:\n```json\n{"action": "click", "x": 100, "y": 50, "confidence": 0.9}\n```'
    calls, clicks = _setup(monkeypatch, reply, "claude")
    assert await vn.vision_navigate("the search box") is True
    assert calls == ["claude"] and clicks == [(100, 50)]


async def test_low_confidence_never_clicks(monkeypatch):
    for provider in ("claude", "gemini"):
        calls, clicks = _setup(monkeypatch, '{"action": "click", "x": 5, "y": 5, "confidence": 0.69}', provider)
        assert await vn.vision_navigate("x") is False
        assert calls == [provider] and clicks == []


def test_claude_request_shape(monkeypatch):
    sent = {}

    class FakeMessages:
        async def create(self, **kw):
            sent.update(kw)

            class R:
                content = [type("B", (), {"type": "text", "text": "{}"})()]
            return R()

    class FakeClient:
        def __init__(self, **kw):
            self.messages = FakeMessages()

    import anthropic, asyncio
    monkeypatch.setattr(anthropic, "AsyncAnthropic", FakeClient)
    jpg = capture.encode(Image.new("RGB", (8, 8)))
    asyncio.run(vn._ask_claude("find it", jpg))
    img = sent["messages"][0]["content"][0]
    assert img["source"]["media_type"] == "image/jpeg"
