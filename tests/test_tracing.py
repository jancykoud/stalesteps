import json

import httpx
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from stalesteps.agent import Agent
from stalesteps.llm import ChatModel
from stalesteps.models import Passage, Tutorial

ANSWERS = [
    {"instructions": [{"quote": "call client.stream()", "claim": "It has a stream method"}]},
    {"origin": "github", "project": "a/b", "files": ["f"], "terms": ["t"]},
    {"verdict": "broken", "passage_index": 0, "quote": "The method was removed"},
]


class OnePassage:
    def search(self, lookup):
        return [Passage(text="The method was removed.", url="u", location="l", version="2")]


@pytest.fixture(scope="module")
def exporter():
    # OpenTelemetry accepts one global provider per process.
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


def test_a_review_is_one_complete_trace(exporter):
    queue = [json.dumps(answer) for answer in ANSWERS]

    def handle(request):
        message = {"message": {"content": queue.pop(0)}}
        return httpx.Response(200, json={"choices": [message], "usage": {"prompt_tokens": 7}})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    model = ChatModel(client, "https://llm.example", "m", "secret")
    Agent(model, OnePassage()).review(Tutorial(title="T", text="Now call client.stream()."))

    spans = exporter.get_finished_spans()
    kinds = sorted(span.attributes["gen_ai.span.kind"] for span in spans)
    assert kinds == ["AGENT", "CHAIN", "GUARDRAIL", "LLM", "LLM", "LLM", "RETRIEVER"]
    assert len({span.context.trace_id for span in spans}) == 1
    [call, *_] = [span for span in spans if span.name == "ask model"]
    assert call.attributes["gen_ai.usage.input_tokens"] == 7
    assert "secret" not in "".join(span.to_json() for span in spans)
