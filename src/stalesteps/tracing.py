"""Records what the agent does, and sends it to Future AGI when its keys are set."""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager

from fi_instrumentation import register
from fi_instrumentation.fi_types import ProjectType
from opentelemetry import trace
from opentelemetry.trace import Span

# Does nothing until `traces_sent` installs a provider.
_tracer = trace.get_tracer("stalesteps")


def span(name: str, kind: str, input: str):
    attributes = {"gen_ai.span.kind": kind, "input.value": input}
    return _tracer.start_as_current_span(name, attributes=attributes)


def set_output(current: Span, output: str) -> None:
    current.set_attribute("output.value", output)


@contextmanager
def traces_sent() -> Iterator[None]:
    """Send the traces of this block to Future AGI, if its two keys are set."""
    if not (os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY")):
        print("Traces are off: FI_API_KEY and FI_SECRET_KEY are not both set.", file=sys.stderr)
        yield
        return
    provider = register(
        project_name=os.environ.get("FI_PROJECT_NAME", "stalesteps"),
        project_type=ProjectType.OBSERVE,
        set_global_tracer_provider=True,
        verbose=False,
    )
    try:
        yield
    finally:
        provider.shutdown()  # Sends what is still waiting.
