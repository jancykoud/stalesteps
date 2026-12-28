import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field

from stalesteps.models import Report, Step


class Status(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Opinion(StrEnum):
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"


class Review(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    title: str
    status: Status = Status.RUNNING
    steps: list[Step] = Field(default_factory=list)
    report: Report | None = None
    error: str | None = None
    # What the person decided, by position in `report.findings`.
    opinions: dict[int, Opinion] = Field(default_factory=dict)


class Store:
    """Keeps reviews in one SQLite file."""

    def __init__(self, path: Path):
        self._path = path
        with closing(self._connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS reviews"
                " (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, body TEXT NOT NULL)"
            )

    def add(self, review: Review) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO reviews VALUES (?, ?, ?)",
                (review.id, review.created_at.isoformat(), review.model_dump_json()),
            )

    def get(self, id: str) -> Review | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT body FROM reviews WHERE id = ?", (id,)).fetchone()
        return Review.model_validate_json(row[0]) if row else None

    def latest(self, limit: int = 50) -> list[Review]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT body FROM reviews ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [Review.model_validate_json(row[0]) for row in rows]

    def change(self, id: str, edit: Callable[[Review], None]) -> Review | None:
        """Read, edit and save in one transaction, so that no change is lost."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT body FROM reviews WHERE id = ?", (id,)).fetchone()
            if row is None:
                return None
            review = Review.model_validate_json(row[0])
            edit(review)
            db.execute("UPDATE reviews SET body = ? WHERE id = ?", (review.model_dump_json(), id))
            return review

    def interrupted(self) -> list[str]:
        """The reviews that were still running when the last server stopped."""
        with closing(self._connect()) as db:
            rows = db.execute("SELECT body FROM reviews ORDER BY created_at").fetchall()
        reviews = [Review.model_validate_json(row[0]) for row in rows]
        return [review.id for review in reviews if review.status is Status.RUNNING]

    def file_of(self, id: str) -> Path:
        """Where Omega saves the progress of a review until it ends."""
        return self._path.with_name(f"{self._path.name}-unfinished") / f"{id}.json"

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)
