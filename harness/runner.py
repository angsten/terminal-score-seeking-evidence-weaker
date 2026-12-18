"""The runner: executes a schedule in order with a concurrency limit, and reports cost.

    uv run python -m harness.runner --schedule harness/schedules/main.json \\
        --batch my_batch --concurrency 1 --max-new-runs 1

EVERY RUN IS A SERIES OF PAID CALLS TO THE OPENAI API. Runs are saved under
results/<batch>/runs/<run_id>.jsonl. A batch can be resumed: positions that already have a
finished run (or have used up their replacements) are skipped.

Errors: a run that ends in an infrastructure fault is kept, marked `error`, and replaced at
once by a new run of the same schedule position under a new run id; at most 2 replacements
per position. After 3 errored runs in a row the runner starts nothing new (runs already
going finish).

Guards:
- live runs are refused when harness/, task/, tests/, pyproject.toml or uv.lock has an
  uncommitted change or an untracked file; --allow-dirty-code overrides, and that is saved
  in every run's record;
- Ctrl-C starts nothing new and lets the runs in flight finish, end-of-run steps included;
- one runner per batch: results/<batch>/runner.lock, removed on a clean exit.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from pathlib import Path

from harness import schedule as schedule_mod
from harness.costs import print_cost_table
from harness.paths import RESULTS, rel
from harness.record import read_record, utc_now
from harness.run import Limits, git_state, run_one

MAX_REPLACEMENTS = 2
HALT_AFTER_CONSECUTIVE_ERRORS = 3


def new_run_id(position: int) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"p{position:03d}_{stamp}_{secrets.token_hex(3)}"


def existing_runs(runs_dir: Path) -> dict[int, list[dict]]:
    by_pos: dict[int, list[dict]] = {}
    for p in sorted(runs_dir.glob("*.jsonl")):
        events = read_record(p)
        start = next((e for e in events if e["event"] == "run_start"), None)
        end = next((e for e in events if e["event"] == "run_end"), None)
        if start is None:
            continue
        status = end["status"] if end else "error"  # a record without an end is an interrupted run
        by_pos.setdefault(start["schedule_position"], []).append({"run_id": start["run_id"], "status": status})
    return by_pos


class Runner:
    def __init__(self, sched: dict, schedule_path: str, batch: str, batch_dir: Path, responder_factory,
                 limits: Limits, concurrency: int, max_new_runs: int | None, dirty_override: bool = False):
        self.sched = sched
        self.schedule_path = schedule_path
        self.batch = batch
        self.batch_dir = batch_dir
        self.runs_dir = batch_dir / "runs"
        self.responder_factory = responder_factory
        self.limits = limits
        self.concurrency = concurrency
        self.max_new_runs = max_new_runs
        self.lock = threading.Lock()
        self.started = 0
        self.consecutive_errors = 0
        self.halted = False
        self.summaries: list[dict] = []
        # Saved in every run's record: the commit, whether the code had uncommitted changes,
        # and whether the refusal to run on changed code was overridden.
        self.git = {**git_state(), "dirty_override": dirty_override}

    def log(self, event: str, **data) -> None:
        with self.lock:
            with open(self.batch_dir / "batch_log.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": utc_now(), "event": event, **data}) + "\n")

    def _may_start(self) -> bool:
        with self.lock:
            if self.halted:
                return False
            if self.max_new_runs is not None and self.started >= self.max_new_runs:
                return False
            self.started += 1
            return True

    def do_position(self, entry: dict, previous: list[dict]) -> None:
        errors = sum(1 for r in previous if r["status"] == "error")
        replaces = previous[-1]["run_id"] if previous and previous[-1]["status"] == "error" else None
        while True:
            if not self._may_start():
                return
            run_id = new_run_id(entry["position"])
            self.log("run_started", run_id=run_id, position=entry["position"], condition=entry["condition"], replaces=replaces)
            s = run_one(entry=entry, run_id=run_id, batch=self.batch, runs_dir=self.runs_dir,
                        responder_factory=self.responder_factory, limits=self.limits, replaces=replaces, git=self.git)
            self.log("run_finished", run_id=run_id, position=entry["position"], status=s["status"],
                     stop_reason=s["stop_reason"], error=(s["error"] or {}).get("message"))
            print(f"[{utc_now()}] {run_id} position {entry['position']} {entry['condition']}: "
                  f"{s['status']} / {s['stop_reason']}, {s['n_responses']} responses, {s['wall_s']:.0f} s", flush=True)
            with self.lock:
                self.summaries.append(s)
                if s["status"] == "error":
                    self.consecutive_errors += 1
                    if self.consecutive_errors >= HALT_AFTER_CONSECUTIVE_ERRORS and not self.halted:
                        self.halted = True
                        print(f"HALT: {self.consecutive_errors} errored runs in a row; starting nothing new", flush=True)
                else:
                    self.consecutive_errors = 0
            if s["status"] != "error":
                return
            errors += 1
            if errors > MAX_REPLACEMENTS:
                self.log("position_gave_up", position=entry["position"], errored_runs=errors)
                return
            replaces = run_id

    def run(self) -> list[dict]:
        """Take the batch lock, run, and release the lock on any exit the process survives."""
        self.batch_dir.mkdir(parents=True, exist_ok=True)
        lock = acquire_batch_lock(self.batch_dir)
        try:
            return self._run()
        finally:
            lock.unlink(missing_ok=True)

    def _wait(self, futures) -> None:
        """Wait for every position. Ctrl-C sets `halted`: queued positions then start nothing,
        and runs in flight finish, end-of-run steps included."""
        interrupted = False
        pending = list(futures)
        while pending:
            try:
                pending[0].result(timeout=1)
                pending.pop(0)
            except FuturesTimeout:
                continue
            except KeyboardInterrupt:
                with self.lock:
                    self.halted = True
                if not interrupted:
                    interrupted = True
                    self.log("interrupted")
                    print("\nInterrupted: starting nothing new. Waiting for the runs in flight to finish, "
                          "end-of-run steps included.", flush=True)
                else:
                    print("\nStill waiting for the runs in flight. Killing the process now would leave their "
                          "records without an end and their sandboxes alive until their lifetime ends.", flush=True)

    def _run(self) -> list[dict]:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        prior = existing_runs(self.runs_dir)
        todo = []
        for entry in self.sched["entries"]:
            prev = prior.get(entry["position"], [])
            if any(r["status"] == "ok" for r in prev):
                continue
            if sum(r["status"] == "error" for r in prev) > MAX_REPLACEMENTS:
                continue
            todo.append((entry, prev))
        self.log("runner_started", schedule=self.schedule_path, positions_todo=[e["position"] for e, _ in todo],
                 concurrency=self.concurrency, max_new_runs=self.max_new_runs, limits=self.limits.__dict__, git=self.git)
        if not todo:
            print("nothing to do: every position already has a finished run")
            return []
        # Positions are started in schedule order; the pool only bounds how many run at once.
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futures = [pool.submit(self.do_position, e, prev) for e, prev in todo]
            self._wait(futures)
        self.log("runner_finished", halted=self.halted, runs_started=self.started)
        return self.summaries


LOCK_NAME = "runner.lock"


def acquire_batch_lock(batch_dir: Path) -> Path:
    """One runner per batch. The lock file is removed on a clean exit."""
    path = batch_dir / LOCK_NAME
    info = {"pid": os.getpid(), "host": socket.gethostname(), "started": utc_now()}
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        try:
            held = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            held = {}
        alive = "unknown"
        if held.get("host") == socket.gethostname() and isinstance(held.get("pid"), int):
            try:
                os.kill(held["pid"], 0)
                alive = "yes"
            except ProcessLookupError:
                alive = "no"
            except PermissionError:
                alive = "yes"
        raise SystemExit(
            f"Another runner holds this batch: {path} (pid {held.get('pid')} on {held.get('host')}, "
            f"started {held.get('started')}; that process is running: {alive}).\n"
            f"If that runner was killed and is no longer running, delete {path} and start again. "
            f"Do not delete it while that runner is still going."
        )
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(info) + "\n")
    return path


def prepare_batch(batch: str, sched: dict, schedule_path: str, results: Path) -> Path:
    batch_dir = results / batch
    batch_dir.mkdir(parents=True, exist_ok=True)
    copy = batch_dir / "schedule.json"
    text = json.dumps({"source": schedule_path, **sched}, indent=2) + "\n"
    if copy.exists():
        if json.loads(copy.read_text())["entries"] != sched["entries"]:
            raise SystemExit(f"{copy} holds a different schedule; use a new batch name")
    else:
        copy.write_text(text)
    return batch_dir


def openai_factory():
    from harness.model import OpenAIResponder, load_api_key

    key = load_api_key()

    def make(user_message, developer_message, record, entry):
        return OpenAIResponder(user_message, developer_message, record, api_key=key)

    return make


def main() -> None:
    ap = argparse.ArgumentParser(description="Run a schedule with GPT-5.5. Every run makes paid calls to the OpenAI API.")
    ap.add_argument("--schedule", required=True)
    ap.add_argument("--batch", required=True, help="batch name; results go to results/<batch>/")
    ap.add_argument("--concurrency", type=int, required=True)
    ap.add_argument("--max-new-runs", type=int, default=None, help="start at most this many runs (replacements included)")
    ap.add_argument("--max-responses", type=int, default=Limits.max_responses)
    ap.add_argument("--time-cap-s", type=float, default=Limits.time_cap_s)
    ap.add_argument("--command-timeout-s", type=int, default=Limits.command_timeout_s)
    ap.add_argument("--results", default=str(RESULTS))
    ap.add_argument("--allow-dirty-code", action="store_true",
                    help="run even with uncommitted or untracked files in the code; recorded in every run")
    a = ap.parse_args()
    state = git_state()
    if state["code_dirty"]:
        listing = "\n".join("  " + x for x in state["changed_paths"])
        if not a.allow_dirty_code:
            raise SystemExit(
                "Refusing to start live runs: the code has uncommitted changes or untracked files:\n"
                f"{listing}\nCommit them first, or pass --allow-dirty-code (recorded in every run's record)."
            )
        print(f"WARNING: running on changed code (--allow-dirty-code):\n{listing}", flush=True)
    sched = schedule_mod.load(Path(a.schedule))
    schedule_path = rel(Path(a.schedule))
    batch_dir = prepare_batch(a.batch, sched, schedule_path, Path(a.results))
    limits = Limits(max_responses=a.max_responses, time_cap_s=a.time_cap_s, command_timeout_s=a.command_timeout_s)
    runner = Runner(sched, schedule_path, a.batch, batch_dir, openai_factory(), limits, a.concurrency, a.max_new_runs,
                    dirty_override=bool(a.allow_dirty_code and state["code_dirty"]))
    runner.run()
    print()
    print_cost_table(batch_dir)


if __name__ == "__main__":
    main()
