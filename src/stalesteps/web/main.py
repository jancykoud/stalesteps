import argparse
from functools import partial
from pathlib import Path

import httpx
import uvicorn

from stalesteps.agent import Agent
from stalesteps.llm import ChatModel, ModelError
from stalesteps.omega import Omega, OmegaError
from stalesteps.sources.all import all_sources
from stalesteps.tracing import traces_sent
from stalesteps.tutorial import read_request
from stalesteps.web.app import create_app
from stalesteps.web.store import Store

_PAGES = Path(__file__).parents[3] / "web" / "dist"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="stalesteps-web", description="Run StaleSteps in a browser."
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data", type=Path, default=Path("stalesteps.db"), help="SQLite file")
    args = parser.parse_args()

    with httpx.Client(timeout=60) as client, traces_sent():
        omega, problem = None, None
        try:
            agent = Agent(ChatModel.from_env(client), all_sources(client))
            omega = Omega(agent, partial(read_request, client))
        except (ModelError, OmegaError) as error:
            problem = str(error)
        # Local only: the server has no accounts, and each review spends model credits.
        uvicorn.run(
            create_app(Store(args.data), omega, problem, _PAGES),
            host="127.0.0.1",
            port=args.port,
        )
