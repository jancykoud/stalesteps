"""These tests run the real Omega. Only the model and the sources are replaced."""

import json
import os
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

from stalesteps.llm import ModelError
from stalesteps.models import Finding, Instruction, Plan, Request, Tutorial, Verdict
from stalesteps.omega import Omega, save_request

STEPS = [Instruction(quote=f"call number {n}", claim=f"claim {n}") for n in range(12)]


class SlowAgent:
    """Checks 12 steps, and writes one line in a file when it starts or ends one."""

    def __init__(self, journal: Path, seconds=0.0, on_done=lambda count: None):
        self._journal = journal
        self._seconds = seconds
        self._on_done = on_done

    def plan(self, tutorial, record):
        self._write("plan")
        return Plan(checks=STEPS, invented=[])

    def check(self, instruction, record):
        self._write(f"start {instruction.claim}")
        time.sleep(self._seconds)
        self._write(f"done {instruction.claim}")
        self._on_done(sum(line.startswith("done") for line in lines(self._journal)))
        return Finding(instruction=instruction, verdict=Verdict.WORKS, explanation="Yes.")

    def _write(self, line):
        with self._journal.open("a") as file:
            file.write(f"{line}\n")


def lines(journal):
    return journal.read_text().splitlines() if journal.exists() else []


def read(request):
    return Tutorial(title="T", text=request.text)


@pytest.fixture
def saved(tmp_path):
    save_request(tmp_path / "review.json", Request(text="Use {{input.url}} and {{ message }}."))
    return tmp_path / "review.json"


def test_a_review_keeps_the_order_and_the_text(saved, tmp_path):
    report = Omega(SlowAgent(tmp_path / "journal"), read).review(saved)
    assert [finding.instruction for finding in report.findings] == STEPS
    assert report.tutorial.text == "Use {{input.url}} and {{ message }}."
    assert not saved.exists()


def test_the_real_error_comes_back(saved):
    class NoAnswer:
        def plan(self, tutorial, record):
            raise ModelError("no answer")

    with pytest.raises(ModelError, match="no answer"):
        Omega(NoAnswer(), read).review(saved)
    assert not saved.exists()


def test_killing_omega_alone_repeats_no_work(saved, tmp_path):
    journal = tmp_path / "journal"

    def kill_once(count):
        if count == 4:
            [process] = omega._running
            process.kill()

    omega = Omega(SlowAgent(journal, 0.2, kill_once), read)
    seen = []
    report = omega.review(saved, seen.append)
    assert [finding.instruction for finding in report.findings] == STEPS
    assert "resume" in [step.name for step in seen]
    assert set(Counter(lines(journal)).values()) == {1}


@pytest.mark.parametrize("sign", [signal.SIGKILL, signal.SIGINT])
def test_a_program_stopped_halfway_goes_on_where_it_was(saved, tmp_path, sign):
    """Kill the whole program, as a power cut would, then start it again."""
    journal = tmp_path / "journal"
    program = subprocess.Popen([sys.executable, __file__, str(saved), str(journal)])
    wait_for(lambda: sum(line.startswith("done") for line in lines(journal)) >= 8)
    wait_for(lambda: finished_checks(saved) >= 8)
    os.kill(program.pid, sign)
    assert program.wait(10) != 0
    before = lines(journal)

    seen = []
    report = Omega(SlowAgent(journal), read).review(saved, seen.append)
    assert [finding.instruction for finding in report.findings] == STEPS
    [resume] = [step for step in seen if step.name == "resume"]
    assert resume.detail.startswith("8 of 12")
    after = lines(journal)[len(before) :]
    assert "plan" not in after
    assert len([line for line in after if line.startswith("done")]) == 4


def finished_checks(saved):
    state = json.loads(saved.read_text()).get("checkpoint", {}).get("state", {})
    children = state.get("inFlightChildRuns", {}).get("checks", {}).get("childRuns", [])
    return sum(child["status"] == "succeeded" for child in children)


def wait_for(condition):
    for _ in range(400):
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("it never happened")


if __name__ == "__main__":
    Omega(SlowAgent(Path(sys.argv[2]), 1.5), read).review(Path(sys.argv[1]))
