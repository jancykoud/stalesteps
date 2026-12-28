import time
from threading import Event

import pytest
from fakes import ScriptedModel
from fastapi.testclient import TestClient

from stalesteps.agent import Agent, Instructions
from stalesteps.llm import ModelError
from stalesteps.models import (
    Instruction,
    Judgement,
    Lookup,
    Origin,
    Passage,
    Request,
    Tutorial,
    Verdict,
)
from stalesteps.omega import Omega, save_request
from stalesteps.tutorial import TutorialError, parse_markdown
from stalesteps.web.app import create_app
from stalesteps.web.store import Review, Status, Store

TEXT = "# Learn Alpha\n\nNow call client.stream() to start.\n"
URL = "https://example.org/learn-alpha"


class OnePassage:
    def search(self, lookup):
        return [Passage(text="The stream method was removed.", url="u", location="l", version="2")]


def agent(*answers):
    return Agent(ScriptedModel(*answers), OnePassage())


def read(request):
    if request.text:
        return parse_markdown(request.text)
    if request.url != URL:
        raise TutorialError("This page does not exist.")
    return Tutorial(title="Learn Alpha", text=TEXT, url=request.url)


def app(store, agent, problem=None):
    return create_app(store, agent and Omega(agent, read), problem)


def outdated():
    return agent(
        Instructions(
            instructions=[Instruction(quote="call client.stream()", claim="stream exists")]
        ),
        Lookup(origin=Origin.GITHUB, project="a/b", files=["f"], terms=["t"]),
        Judgement(verdict=Verdict.BROKEN, passage_index=0, quote="The stream method was removed"),
    )


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "test.db")


def finished(client, id):
    for _ in range(1000):
        review = client.get(f"/api/reviews/{id}").json()
        if review["status"] != "running":
            return review
        time.sleep(0.01)
    raise AssertionError("the review never finished")


def test_from_address_to_corrections(store):
    with TestClient(app(store, outdated())) as client:
        started = client.post("/api/reviews", json={"url": URL})
        assert started.status_code == 202
        url = f"/api/reviews/{started.json()['id']}"
        review = finished(client, started.json()["id"])
        assert review["title"] == "Learn Alpha"
        assert [step["name"] for step in review["steps"]] == [
            "read",
            "extract",
            "plan",
            "search",
            "verdict",
        ]

        assert client.get(f"{url}/corrections").json()["markdown"] is None
        client.put(f"{url}/opinions/0", json={"opinion": "confirmed"})
        note = client.get(f"{url}/corrections").json()["markdown"]
        assert "The stream method was removed" in note and URL in note

        client.put(f"{url}/opinions/0", json={"opinion": "dismissed"})
        assert client.get(f"{url}/corrections").json()["markdown"] is None
        assert client.put(f"{url}/opinions/7", json={"opinion": "confirmed"}).status_code == 404


def test_a_failure_reaches_the_page(store):
    with TestClient(app(store, agent(ModelError("no answer")))) as client:
        id = client.post("/api/reviews", json={"text": TEXT}).json()["id"]
        review = finished(client, id)
        assert review["status"] == "failed" and "no answer" in review["error"]


def test_without_a_model_nothing_starts(store):
    with TestClient(app(store, None, "Missing key")) as client:
        assert client.get("/api/settings").json() == {"ready": False, "problem": "Missing key"}
        assert client.post("/api/reviews", json={"text": TEXT}).status_code == 503


def test_an_unreadable_page_is_reported(store):
    with TestClient(app(store, outdated())) as client:
        id = client.post("/api/reviews", json={"url": URL + "x"}).json()["id"]
        assert "does not exist" in finished(client, id)["error"]


def test_a_review_needs_one_address_or_one_text(store):
    with TestClient(app(store, outdated())) as client:
        for body in ({}, {"text": "  "}, {"url": URL, "text": TEXT}, {"text": "x" * 200_001}):
            assert client.post("/api/reviews", json=body).status_code == 422


def test_a_review_left_by_the_last_server_is_finished(store):
    store.add(Review(id="old", title=URL))
    save_request(store.file_of("old"), Request(url=URL))
    with TestClient(app(store, outdated())) as client:
        review = finished(client, "old")
    assert review["status"] == "done" and review["title"] == "Learn Alpha"
    assert not store.file_of("old").exists()


def test_a_server_that_stops_leaves_its_review_open(store):
    asked = Event()

    class Slow:
        def ask(self, instructions, content, answer):
            asked.set()
            Event().wait()

    with TestClient(app(store, Agent(Slow(), OnePassage()))) as client:
        id = client.post("/api/reviews", json={"text": TEXT}).json()["id"]
        assert asked.wait(20)
    assert store.get(id).status is Status.RUNNING
    assert store.file_of(id).exists()


def test_a_review_that_cannot_go_on_is_closed_at_startup(store):
    store.add(Review(id="old", title="T"))
    with TestClient(app(store, None)):
        assert store.get("old").status is Status.FAILED
