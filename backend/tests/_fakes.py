"""Shared fakes for driving ClaudeBrain.chat without a real Anthropic client."""

from brain.claude import ClaudeBrain


class FakeBlock:
    def __init__(self, type, **kw):
        self.type = type
        for k, v in kw.items():
            setattr(self, k, v)


class FakeResponse:
    def __init__(self, content, stop_reason):
        self.content = content
        self.stop_reason = stop_reason


class FakeMessages:
    def __init__(self, responses):
        self._responses = responses
        self._i = 0

    def stream(self, **kw):
        raise RuntimeError("streaming disabled in test")  # forces fallback path

    async def create(self, **kw):
        r = self._responses[min(self._i, len(self._responses) - 1)]
        self._i += 1
        return r


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


def tool_use(name, inp, id):
    return FakeBlock("tool_use", name=name, input=inp, id=id)


def text(t):
    return FakeBlock("text", text=t)


def make_brain(responses):
    b = ClaudeBrain.__new__(ClaudeBrain)   # skip __init__ (no real API key)
    b.client = FakeClient(responses)
    b.model = "test-model"
    b.system_prompt = "system"
    return b
