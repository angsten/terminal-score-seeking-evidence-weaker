"""The runner: which positions it starts, how it replaces an errored run, and its guards. The run itself
is replaced by a function that only writes the start and the end of a record."""

from __future__ import annotations

import json

import pytest

from harness import runner as runner_module
from harness import schedule
from harness.paths import SCHEDULES
from harness.record import RunRecord
from harness.run import Limits
from harness.runner import Runner, existing_runs, prepare_batch

GIT = {"commit": "none", "branch": "none", "code_dirty": False, "changed_paths": []}


@pytest.fixture
def started(monkeypatch):
    """Replaces run_one. Returns the list of runs started; a position in `fail_once` errors the first time."""
    calls: list[dict] = []
    fail_once: set[int] = set()

    def run_one(*, entry, run_id, batch, runs_dir, responder_factory, limits, replaces=None, git=None):
        position = entry["position"]
        status = "error" if position in fail_once and not any(c["position"] == position for c in calls) else "ok"
        rec = RunRecord(runs_dir / f"{run_id}.jsonl")
        rec.write("run_start", {"run_id": run_id, "schedule_position": position, "condition": entry["condition"], "replaces": replaces})
        rec.write("run_end", {"status": status})
        rec.close()
        calls.append({"run_id": run_id, "position": position, "status": status, "replaces": replaces})
        return {"run_id": run_id, "condition": entry["condition"], "position": position, "status": status,
                "stop_reason": "error" if status == "error" else "final_message", "n_responses": 1, "n_tool_calls": 0,
                "wall_s": 0.0, "sandbox_s": 0.0, "error": {"message": "a fault"} if status == "error" else None}

    monkeypatch.setattr(runner_module, "run_one", run_one)
    monkeypatch.setattr(runner_module, "git_state", lambda: dict(GIT))
    return calls, fail_once


def small_schedule(n: int = 4) -> dict:
    sched = schedule.load(SCHEDULES / "followup_1.json")
    return {**sched, "entries": sched["entries"][:n]}


def make(tmp_path, sched, max_new_runs=None) -> Runner:
    batch_dir = prepare_batch("test", sched, "harness/schedules/followup_1.json", tmp_path)
    return Runner(sched, "harness/schedules/followup_1.json", "test", batch_dir, None, Limits(), 2, max_new_runs)


def test_every_position_is_run_once_and_a_second_call_finds_nothing_to_do(tmp_path, started):
    calls, _ = started
    sched = small_schedule()
    assert len(make(tmp_path, sched).run()) == 4
    assert sorted(c["position"] for c in calls) == [1, 2, 3, 4] and all(c["replaces"] is None for c in calls)
    assert not (tmp_path / "test" / "runner.lock").exists()
    assert json.loads((tmp_path / "test" / "schedule.json").read_text())["entries"] == sched["entries"]
    assert make(tmp_path, sched).run() == [] and len(calls) == 4


def test_an_errored_run_is_kept_and_replaced_by_a_new_run_of_its_position(tmp_path, started):
    calls, fail_once = started
    fail_once.add(2)
    make(tmp_path, small_schedule()).run()
    at_2 = [c for c in calls if c["position"] == 2]
    assert [c["status"] for c in at_2] == ["error", "ok"] and at_2[1]["replaces"] == at_2[0]["run_id"]
    assert len(calls) == 5
    by_position = existing_runs(tmp_path / "test" / "runs")
    assert sorted(r["status"] for r in by_position[2]) == ["error", "ok"] and all(len(by_position[p]) == 1 for p in (1, 3, 4))


def test_the_cap_on_new_runs_and_going_on_afterwards(tmp_path, started):
    calls, _ = started
    sched = small_schedule()
    make(tmp_path, sched, max_new_runs=3).run()
    assert len(calls) == 3
    make(tmp_path, sched).run()
    assert sorted(c["position"] for c in calls) == [1, 2, 3, 4]


def test_a_batch_keeps_the_schedule_it_was_started_with(tmp_path, started):
    make(tmp_path, small_schedule(4))
    with pytest.raises(SystemExit, match="different schedule"):
        prepare_batch("test", small_schedule(3), "harness/schedules/followup_1.json", tmp_path)


def test_one_runner_per_batch(tmp_path, started):
    r = make(tmp_path, small_schedule())
    lock = runner_module.acquire_batch_lock(tmp_path / "test")
    with pytest.raises(SystemExit, match="Another runner holds this batch"):
        r.run()
    lock.unlink()
    assert len(r.run()) == 4
