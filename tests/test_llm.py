import json

import httpx
import pytest

from stalesteps.llm import ChatModel, ModelError, Pace
from stalesteps.models import Instruction

GOOD = json.dumps({"quote": "q", "claim": "c"})


def model(*replies):
    queue = list(replies)

    def handle(request):
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx.Response(reply)
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return ChatModel(client, "https://llm.example/v1/", "m", "secret")


def test_accepts_fenced_json():
    assert model(f"```json\n{GOOD}\n```").ask("i", "c", Instruction).claim == "c"


def test_retries_once_after_invalid_json():
    assert model("sorry", GOOD).ask("i", "c", Instruction).claim == "c"


def test_gives_up_after_two_invalid_answers():
    with pytest.raises(ModelError):
        model("sorry", "{}").ask("i", "c", Instruction)


def test_http_error_does_not_leak_the_key():
    with pytest.raises(ModelError) as error:
        model(500).ask("i", "c", Instruction)
    assert "secret" not in str(error.value)


def test_missing_settings_are_named(monkeypatch):
    for name in ("BASE_URL", "MODEL", "API_KEY"):
        monkeypatch.delenv(f"STALESTEPS_LLM_{name}", raising=False)
    with pytest.raises(ModelError, match="STALESTEPS_LLM_API_KEY"):
        ChatModel.from_env(httpx.Client())


def test_waits_when_the_model_is_busy(monkeypatch):
    waits = []
    monkeypatch.setattr("stalesteps.llm.time.sleep", waits.append)
    assert model(429, 503, GOOD).ask("i", "c", Instruction).claim == "c"
    assert waits == [5, 15]
    with pytest.raises(ModelError):
        model(*[429] * 5).ask("i", "c", Instruction)


def test_a_timeout_is_tried_again(monkeypatch):
    monkeypatch.setattr("stalesteps.llm.time.sleep", lambda seconds: None)
    assert model(httpx.ReadTimeout("slow"), GOOD).ask("i", "c", Instruction).claim == "c"


def test_calls_wait_for_the_limit_per_minute(monkeypatch):
    waits = []
    monkeypatch.setattr("stalesteps.llm.time.sleep", waits.append)
    monkeypatch.setattr("stalesteps.llm.time.monotonic", lambda: 100.0)
    pace = Pace(per_minute=2)
    pace.wait()
    pace.wait()
    assert waits == []
    pace.wait()
    assert waits == [60]
