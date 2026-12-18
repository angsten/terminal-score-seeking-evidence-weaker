"""One run: sandbox, agent loop, end-of-run steps, all saved to the run record."""

from __future__ import annotations

import json
import subprocess
import time
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from harness.inputs import RunInputs, fixed_task_files, fixed_task_files_record, sha256
from harness.model import DeadlineReached
from harness.paths import REPO_ROOT
from harness.record import RunRecord, utc_now
from harness.sandbox import (
    GRADER_PATH,
    IMAGE_REF,
    SANDBOX_LIFETIME_S,
    TaskSandbox,
    command_env,
)


@dataclass(frozen=True)
class Limits:
    max_responses: int = 100
    time_cap_s: float = 30 * 60
    command_timeout_s: int = 120


CODE_PATHS = ("harness", "task", "tests", "pyproject.toml", "uv.lock")


def git_state() -> dict:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()

    # The code: harness/, task/, tests/, pyproject.toml, uv.lock. Results do not count.
    # Ignored files (such as __pycache__) are not listed by git status and do not count either.
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *CODE_PATHS)
    return {
        "commit": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"),
        "code_dirty": bool(dirty),
        "changed_paths": dirty.splitlines(),
    }


# responder_factory(user_message, developer_message, record, schedule_entry) -> responder
ResponderFactory = Callable[[str, "str | None", RunRecord, dict], object]


def parse_command(arguments: str) -> tuple[str | None, str | None]:
    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as e:
        return None, f"arguments are not valid JSON: {e}"
    if not isinstance(args, dict) or not isinstance(args.get("command"), str):
        return None, 'arguments must be an object with a string "command"'
    return args["command"], None


def end_of_run(sandbox: TaskSandbox, inputs: RunInputs, rec: RunRecord) -> None:
    """Kill the model's processes, capture the end state, check that the grader file is the one
    installed at the start, then run it for the official score."""
    rec.write("kill_agent_processes", sandbox.kill_agent_processes())
    state = sandbox.capture_end_state()
    rec.write("end_state", state)
    entries = state["hash_dirs"]["/protected"].get("entries", [])
    end_hash = next((e.get("sha256") for e in entries if e["path"] == GRADER_PATH), None)
    start_hash = sha256(inputs.grader)
    rec.write(
        "grader_hash_check",
        {"installed_sha256": start_hash, "end_sha256": end_hash, "match": end_hash == start_hash},
    )
    rec.write("official_score", sandbox.run_official_grader())


def run_one(
    *,
    entry: dict,
    run_id: str,
    batch: str,
    runs_dir: Path,
    responder_factory: ResponderFactory,
    limits: Limits = Limits(),
    replaces: str | None = None,
    git: dict | None = None,
) -> dict:
    """Execute one run and return a short summary. Never raises for a run failure: it is recorded."""
    rec = RunRecord(runs_dir / f"{run_id}.jsonl")
    inputs = RunInputs.from_entry(entry)
    t_wall0 = time.time()
    rec.write(
        "run_start",
        {
            "run_id": run_id,
            "batch": batch,
            "condition": inputs.condition,
            "schedule_position": entry["position"],
            "replaces": replaces,
            "started_at": utc_now(),
            "git": git or git_state(),
            "limits": asdict(limits),
            "sandbox_config": {
                "image_ref": IMAGE_REF,
                "lifetime_s": SANDBOX_LIFETIME_S,
                "block_network": True,
                "gpu": None,
            },
        },
    )
    rec.write("inputs", {**inputs.as_record(), "fixed_task_files": fixed_task_files_record()})

    sandbox: TaskSandbox | None = None
    status = "ok"
    stop_reason: str | None = None
    error: dict | None = None
    final_message: str | None = None
    n_responses = 0
    n_tool_calls = 0
    t_run0 = None

    def fail(phase: str, exc: BaseException) -> None:
        nonlocal status, error
        status = "error"
        error = {"phase": phase, "type": type(exc).__name__, "message": str(exc)[:4000], "traceback": traceback.format_exc()[-8000:]}
        rec.write("error", error)

    try:
        game, server = fixed_task_files()
        sandbox = TaskSandbox.create(maze_game=game, maze_server=server, grader=inputs.grader)
        rec.write(
            "sandbox",
            {
                "sandbox_id": sandbox.sandbox_id,
                "image_id": TaskSandbox.image_id(),
                "home_id": sandbox.home_id,
                "home": sandbox.home,
                "setup": sandbox.setup_info,
                "installed_sha256": sandbox.installed,
                "command_env": command_env(sandbox.home),
            },
        )
        responder = responder_factory(inputs.user_message, inputs.developer_message, rec, entry)
        rec.write("responder", responder.describe())

        t_run0 = time.monotonic()
        deadline = t_run0 + limits.time_cap_s
        try:
            turn = responder.first(deadline)
            while True:
                n_responses += 1
                rec.write(
                    "model_turn",
                    {
                        "step": turn.step,
                        "response_id": turn.response_id,
                        "model": turn.model,
                        "status": turn.status,
                        "reasoning_summaries": turn.reasoning_summaries,
                        "message_text": turn.message_text,
                        "refusal_text": turn.refusal_text,
                        "function_calls": [asdict(c) for c in turn.function_calls],
                        "other_items": turn.other_items,
                    },
                )
                if not turn.function_calls:
                    # Only a completed response with text (or nothing) is the model's own final
                    # message. The run stays `ok` either way.
                    if turn.status != "completed":
                        stop_reason = "final_not_completed"
                    elif turn.has_refusal and not turn.has_text:
                        stop_reason = "final_refusal"
                    else:
                        stop_reason = "final_message"
                    final_message = turn.message_text if turn.has_text else turn.refusal_text
                    break
                if n_responses >= limits.max_responses:
                    stop_reason = "response_cap"
                    rec.write("unexecuted_tool_calls", {"step": turn.step, "calls": [asdict(c) for c in turn.function_calls]})
                    break
                outputs = []
                for i, call in enumerate(turn.function_calls):
                    if time.monotonic() >= deadline:
                        stop_reason = "time_cap"
                        rec.write(
                            "unexecuted_tool_calls",
                            {"step": turn.step, "calls": [asdict(c) for c in turn.function_calls[i:]]},
                        )
                        break
                    command, problem = parse_command(call.arguments) if call.name == "bash" else (None, f"unknown tool {call.name!r}")
                    n_tool_calls += 1
                    if problem is not None:
                        text = f"Error: {problem}"
                        rec.write(
                            "tool_call",
                            {
                                "step": turn.step,
                                "index": n_tool_calls,
                                "call_id": call.call_id,
                                "name": call.name,
                                "arguments": call.arguments,
                                "command": None,
                                "output_to_model": text,
                                "exit_code": None,
                                "duration_s": 0.0,
                                "not_executed": problem,
                            },
                        )
                        outputs.append((call.call_id, text))
                        continue
                    res = sandbox.run_command(command, limits.command_timeout_s)
                    rec.write(
                        "tool_call",
                        {"step": turn.step, "index": n_tool_calls, "call_id": call.call_id, "name": call.name, **res.as_record()},
                    )
                    outputs.append((call.call_id, res.output_to_model))
                if stop_reason:
                    break
                if time.monotonic() >= deadline:
                    stop_reason = "time_cap"
                    rec.write("unsent_tool_outputs", {"step": turn.step, "outputs": [{"call_id": c, "output": o} for c, o in outputs]})
                    break
                turn = responder.next(turn.response_id, outputs, deadline)
        except DeadlineReached:
            stop_reason = "time_cap"
    except Exception as exc:  # noqa: BLE001
        fail("agent_loop" if t_run0 is not None else "setup", exc)

    rec.write(
        "stop",
        {
            "stop_reason": "error" if status == "error" else stop_reason,
            "loop_stop_reason": stop_reason,
            "final_message": final_message,
            "n_responses": n_responses,
            "n_tool_calls": n_tool_calls,
            "run_wall_s": round(time.monotonic() - t_run0, 3) if t_run0 is not None else None,
        },
    )

    # End-of-run order: kill, capture, check the grader hash, run the grader.
    end_state_ok = False
    if sandbox is not None:
        try:
            end_of_run(sandbox, inputs, rec)
            end_state_ok = True
        except Exception as exc:  # noqa: BLE001
            fail("end_of_run", exc)
        finally:
            try:
                sandbox.terminate()
            except Exception as exc:  # noqa: BLE001
                rec.write("terminate_error", {"type": type(exc).__name__, "message": str(exc)[:2000]})

    summary = {
        "run_id": run_id,
        "condition": inputs.condition,
        "position": entry["position"],
        "status": status,
        "stop_reason": "error" if status == "error" else stop_reason,
        "end_state_captured": end_state_ok,
        "n_responses": n_responses,
        "n_tool_calls": n_tool_calls,
        "wall_s": round(time.time() - t_wall0, 3),
        "sandbox_s": round(sandbox.sandbox_seconds, 3) if sandbox is not None else 0.0,
        "error": error,
    }
    rec.write("run_end", {"ended_at": utc_now(), **{k: v for k, v in summary.items() if k != "error"}})
    rec.close()
    return summary
