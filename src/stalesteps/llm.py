import json
import os
import time
from collections import deque
from threading import Lock
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from stalesteps.tracing import set_output, span

# Free plans allow few calls per minute, so wait and try again.
_BUSY = {429, 503}
_WAITS = (5, 15, 30, 60)
# Seconds given to each try.
_TIMEOUTS = (15, 25, 40, 60, 90)
_TOKENS = {
    "gen_ai.usage.input_tokens": "prompt_tokens",
    "gen_ai.usage.output_tokens": "completion_tokens",
    "gen_ai.usage.total_tokens": "total_tokens",
}

T = TypeVar("T", bound=BaseModel)


class ModelError(Exception):
    """The model did not return a usable answer."""


class Model(Protocol):
    def ask(self, instructions: str, content: str, answer: type[T]) -> T: ...


class ChatModel:
    """Any endpoint that speaks the OpenAI chat completions format."""

    def __init__(
        self,
        client: httpx.Client,
        base_url: str,
        model: str,
        api_key: str,
        per_minute: int | None = None,
    ):
        self._client = client
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._pace = Pace(per_minute)

    @classmethod
    def from_env(cls, client: httpx.Client) -> "ChatModel":
        names = ("STALESTEPS_LLM_BASE_URL", "STALESTEPS_LLM_MODEL", "STALESTEPS_LLM_API_KEY")
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise ModelError(f"Missing environment variables: {', '.join(missing)}")
        per_minute = os.environ.get("STALESTEPS_LLM_CALLS_PER_MINUTE")
        if per_minute and not per_minute.isdecimal():
            raise ModelError("STALESTEPS_LLM_CALLS_PER_MINUTE must be a whole number.")
        limit = int(per_minute) if per_minute else None
        return cls(client, *(os.environ[name] for name in names), per_minute=limit)

    def ask(self, instructions: str, content: str, answer: type[T]) -> T:
        schema = json.dumps(answer.model_json_schema())
        messages = [
            {
                "role": "system",
                "content": f"{instructions}\n\nReply with JSON only, matching:\n{schema}",
            },
            {"role": "user", "content": content},
        ]
        for attempt in range(2):
            reply = self._complete(messages)
            try:
                return answer.model_validate_json(_strip_fence(reply))
            except ValidationError as error:
                if attempt == 1:
                    raise ModelError("The model did not return valid JSON twice.") from error
                messages += [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": f"Invalid answer, fix it:\n{error}"},
                ]
        raise AssertionError("unreachable")

    def _complete(self, messages: list[dict]) -> str:
        payload = {"model": self._model, "messages": messages, "temperature": 0}
        with span("ask model", "LLM", json.dumps(messages)) as current:
            current.set_attribute("gen_ai.request.model", self._model)
            try:
                body = self._post(payload).json()
                reply = body["choices"][0]["message"]["content"] or ""
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as error:
                raise ModelError(f"The model call failed: {error}") from error
            set_output(current, reply)
            usage = body.get("usage") or {}
            for ours, theirs in _TOKENS.items():
                if theirs in usage:
                    current.set_attribute(ours, usage[theirs])
            return reply

    def _post(self, payload: dict) -> httpx.Response:
        waits = iter(_WAITS)
        for timeout in _TIMEOUTS:
            last = timeout == _TIMEOUTS[-1]
            self._pace.wait()
            try:
                response = self._client.post(
                    self._url, json=payload, headers=self._headers, timeout=timeout
                )
            except httpx.TimeoutException:
                # A call that hangs rarely ends, while the same call sent again is often quick.
                if last:
                    raise
                continue
            except httpx.TransportError:
                if last:
                    raise
            else:
                if response.status_code not in _BUSY or last:
                    return response.raise_for_status()
            time.sleep(next(waits))
        raise AssertionError("unreachable")


class Pace:
    """Keeps the calls of all threads under the limit per minute of a free plan."""

    def __init__(self, per_minute: int | None):
        self._sent: deque[float] | None = deque(maxlen=per_minute) if per_minute else None
        self._lock = Lock()

    def wait(self) -> None:
        if self._sent is None:
            return
        with self._lock:
            if len(self._sent) == self._sent.maxlen:
                time.sleep(max(0, self._sent[0] + 60 - time.monotonic()))
            self._sent.append(time.monotonic())


def _strip_fence(reply: str) -> str:
    reply = reply.strip()
    if reply.startswith("```"):
        reply = reply.split("\n", 1)[-1].rsplit("```", 1)[0]
    return reply
