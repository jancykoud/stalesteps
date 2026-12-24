import json
import os
import time
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from stalesteps.tracing import set_output, span

# Free plans allow few calls per minute, so wait and try again.
_BUSY = {429, 503}
_WAITS = (5, 15, 30, 60)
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

    def __init__(self, client: httpx.Client, base_url: str, model: str, api_key: str):
        self._client = client
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"}

    @classmethod
    def from_env(cls, client: httpx.Client) -> "ChatModel":
        names = ("STALESTEPS_LLM_BASE_URL", "STALESTEPS_LLM_MODEL", "STALESTEPS_LLM_API_KEY")
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise ModelError(f"Missing environment variables: {', '.join(missing)}")
        return cls(client, *(os.environ[name] for name in names))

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
        for wait in (*_WAITS, None):
            try:
                response = self._client.post(self._url, json=payload, headers=self._headers)
                if response.status_code not in _BUSY or wait is None:
                    return response.raise_for_status()
            except httpx.TransportError:
                if wait is None:
                    raise
            time.sleep(wait)
        raise AssertionError("unreachable")


def _strip_fence(reply: str) -> str:
    reply = reply.strip()
    if reply.startswith("```"):
        reply = reply.split("\n", 1)[-1].rsplit("```", 1)[0]
    return reply
