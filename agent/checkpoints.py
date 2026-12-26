"""Durable graph state, so a pending approval survives a restart."""
import os
import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from agent.config import ROOT


def sqlite_checkpointer(path: str | Path | None = None) -> SqliteSaver:
    target = Path(path or os.getenv("CHECKPOINT_DB") or ROOT / "data" / "gigbid.sqlite")
    target.parent.mkdir(parents=True, exist_ok=True)
    # SqliteSaver serialises access with its own lock, so sharing the connection is safe.
    return SqliteSaver(sqlite3.connect(target, check_same_thread=False))
