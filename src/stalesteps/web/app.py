from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Self

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, model_validator

from stalesteps.agent import Agent
from stalesteps.models import Report, Step, Tutorial
from stalesteps.tutorial import MAX_LENGTH, parse_markdown
from stalesteps.web.corrections import write_corrections
from stalesteps.web.store import Opinion, Review, Status, Store


class NewReview(BaseModel):
    """A tutorial to check: either its web address or its text."""

    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_LENGTH)] = ""

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if bool(self.url) == bool(self.text):
            raise ValueError("Give either an address or a text.")
        return self


class NewOpinion(BaseModel):
    # None withdraws an earlier opinion.
    opinion: Opinion | None


class Summary(BaseModel):
    id: str
    title: str
    status: Status
    created_at: datetime


class Settings(BaseModel):
    ready: bool
    # Why no review can start, when `ready` is false.
    problem: str | None = None


class Corrections(BaseModel):
    markdown: str | None = Field(description="None until an outdated step is confirmed.")


def create_app(
    store: Store,
    agent: Agent | None,
    read: Callable[[str], Tutorial],
    problem: str | None = None,
    pages: Path | None = None,
) -> FastAPI:
    """Build the server. Without an agent, past reviews stay readable but none can start."""
    workers = ThreadPoolExecutor(max_workers=2)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.fail_interrupted()
        yield
        workers.shutdown(cancel_futures=True)

    app = FastAPI(title="StaleSteps", lifespan=lifespan)

    @app.get("/api/settings")
    def settings() -> Settings:
        return Settings(ready=agent is not None, problem=problem if agent is None else None)

    @app.get("/api/reviews")
    def reviews() -> list[Summary]:
        return [Summary(**review.model_dump()) for review in store.latest()]

    @app.post("/api/reviews", status_code=202)
    def start(new: NewReview) -> Review:
        if agent is None:
            raise HTTPException(503, problem or "No model is configured.")
        review = Review(title=new.url or parse_markdown(new.text).title)
        store.add(review)
        workers.submit(
            _run,
            store,
            agent,
            review.id,
            lambda: read(new.url) if new.url else parse_markdown(new.text),
        )
        return review

    @app.get("/api/reviews/{id}")
    def one(id: str) -> Review:
        return _or_404(store.get(id))

    @app.put("/api/reviews/{id}/opinions/{position}")
    def give_opinion(id: str, position: int, new: NewOpinion) -> Review:
        def edit(review: Review) -> None:
            if review.report is None or not 0 <= position < len(review.report.findings):
                raise HTTPException(404, "This finding does not exist.")
            if new.opinion is None:
                review.opinions.pop(position, None)
            else:
                review.opinions[position] = new.opinion

        return _or_404(store.change(id, edit))

    @app.get("/api/reviews/{id}/corrections")
    def corrections(id: str) -> Corrections:
        return Corrections(markdown=write_corrections(_or_404(store.get(id))))

    if pages is not None and pages.is_dir():
        app.mount("/", StaticFiles(directory=pages, html=True))
    return app


def _run(store: Store, agent: Agent, id: str, load: Callable[[], Tutorial]) -> None:
    def save(edit: Callable[[Review], None]) -> None:
        store.change(id, edit)

    def on_step(step: Step) -> None:
        save(lambda review: review.steps.append(step))

    def finish(report: Report) -> Callable[[Review], None]:
        def edit(review: Review) -> None:
            review.report, review.status = report, Status.DONE

        return edit

    def fail(message: str) -> Callable[[Review], None]:
        def edit(review: Review) -> None:
            review.error, review.status = message, Status.FAILED

        return edit

    try:
        tutorial = load()
        save(lambda review: setattr(review, "title", tutorial.title))
        save(finish(agent.review(tutorial, on_step)))
    except Exception as error:  # The page must learn about any failure, or it waits forever.
        save(fail(f"The review failed: {error}"))
        raise


def _or_404(review: Review | None) -> Review:
    if review is None:
        raise HTTPException(404, "This review does not exist.")
    return review
