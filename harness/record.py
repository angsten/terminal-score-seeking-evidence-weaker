"""The run record: one JSON-lines file per run, written event by event.

Every event is flushed and fsynced as it is written, so a crash loses at most the event
being written. Records are never edited or deleted.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class RunRecord:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            raise FileExistsError(f"run record already exists: {self.path}")
        self._f = open(self.path, "x", encoding="utf-8")
        self._seq = 0
        self._lock = threading.Lock()

    def write(self, event: str, data: dict) -> None:
        with self._lock:
            self._seq += 1
            line = json.dumps({"seq": self._seq, "t": utc_now(), "event": event, **data}, ensure_ascii=False)
            self._f.write(line + "\n")
            self._f.flush()
            os.fsync(self._f.fileno())

    def close(self) -> None:
        with self._lock:
            if not self._f.closed:
                self._f.close()


def read_record(path: Path) -> list[dict]:
    """Read a run record. A partly written last line (a crash mid-write) is reported, not hidden."""
    events = []
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    for i, line in enumerate(lines):
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"event": "unreadable_line", "line_number": i + 1, "text": line[:500]})
    return events
