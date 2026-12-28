"""Runs a review as an Omega workflow, which survives being stopped halfway.

Omega (omega/review.mjs, in Node.js) decides what runs next, starts the checks in parallel and
saves a checkpoint after each one. The tools it calls are the functions of `Agent`, here.
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import Future
from contextvars import copy_context
from pathlib import Path
from threading import Lock, Thread

from stalesteps.agent import Agent, Record
from stalesteps.models import Instruction, Report, Request, Step, Tutorial
from stalesteps.tracing import set_output, span

_FOLDER = Path(__file__).parents[2] / "omega"
_NODE = (22, 18)
_MAX_RESTARTS = 5


class OmegaError(Exception):
    """Omega could not run the review."""


class Interrupted(Exception):
    """The review was stopped. Its file is kept, so that it can go on later."""


def save_request(saved: Path, request: Request) -> None:
    """Write the file of a review that has not started yet."""
    saved.parent.mkdir(parents=True, exist_ok=True)
    unfinished = saved.with_name(f"{saved.name}.tmp")
    unfinished.write_text(json.dumps({"request": request.model_dump()}), encoding="utf-8")
    unfinished.replace(saved)


class Omega:
    def __init__(self, agent: Agent, read: Callable[[Request], Tutorial], folder: Path = _FOLDER):
        node = shutil.which("node")
        if node is None or _version(node) < _NODE:
            raise OmegaError(f"Omega needs Node.js {_NODE[0]}.{_NODE[1]} or later.")
        if not (folder / "node_modules").is_dir():
            raise OmegaError("Omega is not installed. Run: npm --prefix omega ci")
        self._command = [node, str(folder / "review.mjs")]
        self._agent = agent
        self._read = read
        self._lock = Lock()
        self._running: set[subprocess.Popen] = set()
        self._stopping = False

    def review(self, saved: Path, on_step: Record = lambda step: None) -> Report:
        """Do the review that `save_request` wrote in this file, or what is left of it.

        The file disappears when the review ends, whatever its result.
        """
        steps: list[Step] = []

        def record(step: Step) -> None:
            steps.append(step)
            on_step(step)

        request = json.loads(saved.read_text(encoding="utf-8"))["request"]
        with span("review", "AGENT", request["url"] or request["text"]) as current:
            tools = _Tools(self._agent, self._read, record)
            for _ in range(_MAX_RESTARTS + 1):
                output = self._run(saved, tools, record)
                if output is not None:
                    break
                if self._stopping:
                    raise Interrupted
            else:
                saved.unlink()
                raise OmegaError(f"Omega stopped {_MAX_RESTARTS + 1} times during this review.")
            saved.unlink()
            if "failed" in output:
                raise tools.failure or OmegaError(f"Omega failed: {output['failed']}")
            report = Report.model_validate({**output["report"], "steps": steps})
            verdicts = [f"{f.verdict}: {f.instruction.claim}" for f in report.findings]
            set_output(current, "\n".join(verdicts))
            return report

    def stop(self) -> None:
        """Stop the running reviews at once. Each one goes on from its file next time."""
        with self._lock:
            self._stopping = True
            for process in self._running:
                process.kill()

    def _run(self, saved: Path, tools: "_Tools", record: Record) -> dict | None:
        """Return the last message of Omega, or None when it was killed before the end."""
        with self._lock:
            if self._stopping:
                return None
            process = subprocess.Popen(
                [*self._command, str(saved)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                encoding="utf-8",
                # Our keys stay here: Omega calls no model and sends no trace by itself.
                env=_environment(),
                # Ctrl-C reaches this process only, which then stops Omega in good order.
                start_new_session=True,
            )
            self._running.add(process)
        answering = Lock()

        def answer(message: dict) -> None:
            with answering:
                try:
                    process.stdin.write(json.dumps(message) + "\n")
                    process.stdin.flush()
                except (OSError, ValueError):
                    pass  # Omega was killed. The next one asks again.

        try:
            for line in process.stdout:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue  # Killed in the middle of a line.
                if "call" in message:
                    tools.call(message, answer)
                elif "resumed" in message:
                    record(Step(name="resume", detail=_progress(message)))
                else:
                    return message
            return None
        finally:
            with self._lock:
                self._running.discard(process)
            process.kill()
            process.wait()
            with answering:
                process.stdout.close()
                try:
                    process.stdin.close()
                except OSError:
                    pass


class _Tools:
    """Answers the calls of Omega for one review.

    When Omega alone was killed, the calls it had started go on here. The next Omega asks for the
    same ones and gets those answers, so that no work is done twice.
    """

    def __init__(self, agent: Agent, read: Callable[[Request], Tutorial], record: Record):
        self._agent = agent
        self._read = read
        self._record = record
        self._answers: dict[str, Future] = {}
        # The exception behind Omega's error message.
        self.failure: Exception | None = None

    def call(self, message: dict, answer: Callable[[dict], None]) -> None:
        name, input = message["tool"], message["input"]
        key = json.dumps([name, input], sort_keys=True)
        future = self._answers.get(key)
        if future is None:
            future = self._answers[key] = Future()
            work = copy_context().run  # Keeps the spans inside this review.
            # A daemon does not hold back a server that is asked to stop.
            Thread(target=work, args=(self._work, future, name, input), daemon=True).start()

        def reply(done: Future) -> None:
            error = done.exception()
            result = {"error": str(error)} if error else {"output": done.result()}
            answer({"call": message["call"], **result})

        future.add_done_callback(reply)

    def _work(self, future: Future, name: str, input: dict) -> None:
        try:
            output = getattr(self, f"_{name}_tool")(input)
        except Exception as error:
            self.failure = error
            future.set_exception(error)
        else:
            future.set_result(output)

    def _read_tool(self, input: dict) -> dict:
        tutorial = self._read(Request.model_validate(input))
        self._record(Step(name="read", detail=tutorial.title))
        return tutorial.model_dump(mode="json")

    def _plan_tool(self, input: dict) -> dict:
        tutorial = Tutorial.model_validate(input["tutorial"])
        return self._agent.plan(tutorial, self._record).model_dump(mode="json")

    def _check_tool(self, input: dict) -> dict:
        step = Instruction.model_validate(input["step"])
        return self._agent.check(step, self._record).model_dump(mode="json")


def _version(node: str) -> tuple[int, ...]:
    answer = subprocess.run([node, "--version"], capture_output=True, text=True).stdout
    return tuple(int(part) for part in re.findall(r"\d+", answer)[:2])


def _environment() -> dict[str, str]:
    kept = {name: os.environ[name] for name in ("PATH", "HOME", "SYSTEMROOT") if name in os.environ}
    return {**kept, "NODE_NO_WARNINGS": "1", "OMEGA_FI_TRACING": "off"}


def _progress(message: dict) -> str:
    if message["planned"] is None:
        return "the steps were not listed yet"
    return f"{message['resumed']} of {message['planned']} steps were already checked"
