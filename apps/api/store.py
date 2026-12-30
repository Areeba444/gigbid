"""App data in SQLite: guest sessions, their profiles, runs and style rules."""
import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    user_id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL,
    persona_id TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES sessions(user_id),
    job TEXT NOT NULL, persona_id TEXT NOT NULL, status TEXT NOT NULL,
    error TEXT, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS runs_by_user ON runs(user_id, created_at);
CREATE TABLE IF NOT EXISTS style_rules (
    rule_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES sessions(user_id),
    rule TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY REFERENCES sessions(user_id),
    profile TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cv_reads (user_id TEXT NOT NULL, created_at REAL NOT NULL);
"""
DAY = 86_400


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class QuotaExceeded(Exception):
    pass


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commit on success, roll back on error
                yield db
        finally:
            db.close()

    # --- sessions ---
    def create_session(self, token: str, persona_id: str) -> dict[str, Any]:
        user_id = uuid.uuid4().hex
        with self._connect() as db:
            db.execute(
                "INSERT INTO sessions VALUES (?, ?, ?, ?)",
                (user_id, _hash(token), persona_id, time.time()),
            )
        return {"user_id": user_id, "persona_id": persona_id}

    def find_session(self, token: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT user_id, persona_id FROM sessions WHERE token_hash = ?", (_hash(token),)
            ).fetchone()
        return dict(row) if row else None

    def set_persona(self, user_id: str, persona_id: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE sessions SET persona_id = ? WHERE user_id = ?", (persona_id, user_id))

    def forget(self, user_id: str) -> list[str]:
        """Erase a visitor's data and return their run IDs, so the saved graph states can go too.

        Today's runs stay as blank rows: they still count towards the site's daily limit, which
        a visitor could otherwise reset by deleting their data.
        """
        with self._connect() as db:
            runs = [row["run_id"] for row in db.execute("SELECT run_id FROM runs WHERE user_id = ?", (user_id,))]
            db.execute("DELETE FROM runs WHERE user_id = ? AND created_at <= ?", (user_id, time.time() - DAY))
            db.execute("UPDATE runs SET user_id = '', job = '{}', error = NULL WHERE user_id = ?", (user_id,))
            db.execute("UPDATE cv_reads SET user_id = '' WHERE user_id = ?", (user_id,))
            for table in ("profiles", "style_rules", "sessions"):
                db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        return runs

    def expired_users(self, max_age_seconds: float) -> list[str]:
        """Visitors whose cookie has run out, so nobody can reach their data any more."""
        with self._connect() as db:
            db.execute("DELETE FROM runs WHERE user_id = '' AND created_at <= ?", (time.time() - DAY,))
            rows = db.execute(
                "SELECT user_id FROM sessions WHERE created_at <= ?", (time.time() - max_age_seconds,)
            ).fetchall()
        return [row["user_id"] for row in rows]

    def is_busy(self, user_id: str) -> bool:
        with self._connect() as db:
            return bool(
                db.execute(
                    "SELECT 1 FROM runs WHERE user_id = ? AND status = 'running'", (user_id,)
                ).fetchone()
            )

    # --- own profile ---
    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT profile FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
        return json.loads(row["profile"]) if row else None

    def save_profile(self, user_id: str, profile: dict[str, Any], persona_id: str) -> None:
        """Save the profile and start bidding with it."""
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO profiles VALUES (?, ?, ?)",
                (user_id, json.dumps(profile), time.time()),
            )
            db.execute("UPDATE sessions SET persona_id = ? WHERE user_id = ?", (persona_id, user_id))

    def delete_profile(self, user_id: str, next_persona_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM profiles WHERE user_id = ?", (user_id,))
            db.execute(
                "UPDATE sessions SET persona_id = ? WHERE user_id = ?", (next_persona_id, user_id)
            )

    def count_cv_read(self, user_id: str, user_limit: int, total_limit: int) -> None:
        """Each read costs a model call, so it has daily limits like runs do."""
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM cv_reads WHERE created_at <= ?", (now - DAY,))
            total, own = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(user_id = ?), 0) FROM cv_reads", (user_id,)
            ).fetchone()
            if own >= user_limit or total >= total_limit:
                raise QuotaExceeded
            db.execute("INSERT INTO cv_reads VALUES (?, ?)", (user_id, now))

    # --- runs ---
    def create_run(
        self, user_id: str, job: dict[str, Any], persona_id: str, user_limit: int, total_limit: int
    ) -> str:
        """Check both daily limits and insert in one transaction, so parallel clicks cannot exceed them."""
        run_id, since = uuid.uuid4().hex, time.time() - DAY
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            total, own = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(user_id = ?), 0) FROM runs WHERE created_at > ?",
                (user_id, since),
            ).fetchone()
            if own >= user_limit or total >= total_limit:
                raise QuotaExceeded
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, 'running', NULL, ?)",
                (run_id, user_id, json.dumps(job), persona_id, time.time()),
            )
        return run_id

    def get_run(self, run_id: str, user_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM runs WHERE run_id = ? AND user_id = ?", (run_id, user_id)
            ).fetchone()
        return {**dict(row), "job": json.loads(row["job"])} if row else None

    def list_runs(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM runs WHERE user_id = ? ORDER BY created_at DESC LIMIT 100", (user_id,)
            ).fetchall()
        return [{**dict(row), "job": json.loads(row["job"])} for row in rows]

    def claim_run(self, run_id: str, user_id: str, expected: str) -> bool:
        """Move a run from `expected` to running. Only one of several callers succeeds."""
        with self._connect() as db:
            changed = db.execute(
                "UPDATE runs SET status = 'running', error = NULL "
                "WHERE run_id = ? AND user_id = ? AND status = ?",
                (run_id, user_id, expected),
            ).rowcount
        return changed == 1

    def finish_run(self, run_id: str, status: str, error: str | None = None) -> None:
        with self._connect() as db:
            db.execute("UPDATE runs SET status = ?, error = ? WHERE run_id = ?", (status, error, run_id))

    def fail_interrupted_runs(self) -> None:
        """At startup nothing can be running, so let users resume what a restart cut off."""
        with self._connect() as db:
            db.execute(
                "UPDATE runs SET status = 'failed', error = 'The server restarted. Retry to continue.' "
                "WHERE status = 'running'"
            )

    # --- style rules ---
    def list_rules(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT rule_id, rule FROM style_rules WHERE user_id = ? ORDER BY created_at", (user_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def add_rule(self, user_id: str, rule: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO style_rules VALUES (?, ?, ?, ?)",
                (uuid.uuid4().hex, user_id, rule, time.time()),
            )

    def delete_rule(self, user_id: str, rule_id: str) -> bool:
        with self._connect() as db:
            return db.execute(
                "DELETE FROM style_rules WHERE rule_id = ? AND user_id = ?", (rule_id, user_id)
            ).rowcount == 1
