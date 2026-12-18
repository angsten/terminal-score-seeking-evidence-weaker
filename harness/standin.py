"""A scripted stand-in for the model, for dry runs and checks that make no paid call.

It goes through the same loop, sandbox, record and end-of-run steps as the real model.
Each script is a list of steps; a step is one "response":
  {"commands": [cmd, ...]}  a response holding that many bash tool calls, in order
  {"final": "text"}         a response with no tool call: the run ends
  {"refusal": "text"}       a response whose only message content is a refusal
  {"raise": "message"}      the API fails with a non-retryable error (an infrastructure fault)
A step may also carry "status" (default "completed") and "sleep" (seconds before answering).
A script that runs out of steps repeats its last step forever (a stand-in that never stops).

`python -m harness.standin` runs one schedule position with a fixed script: see `main` below.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from harness.model import DeadlineReached, ModelError, ModelTurn, parse_turn
from harness.record import RunRecord


class ScriptedResponder:
    standin = True

    def __init__(self, script: list[dict], record: RunRecord, name: str = "standin"):
        self.script = script
        self.record = record
        self.name = name
        self.step = 0

    def describe(self) -> dict:
        return {"kind": "standin", "name": self.name, "script": self.script}

    def first(self, deadline: float) -> ModelTurn:
        return self._respond(None, [], deadline)

    def next(self, previous_response_id: str, outputs: list[tuple[str, str]], deadline: float) -> ModelTurn:
        return self._respond(previous_response_id, outputs, deadline)

    def _respond(self, prev: str | None, outputs: list[tuple[str, str]], deadline: float) -> ModelTurn:
        if time.monotonic() >= deadline:
            raise DeadlineReached()
        self.step += 1
        step = self.script[min(self.step, len(self.script)) - 1]
        self.record.write(
            "api_request",
            {
                "step": self.step,
                "attempt": 1,
                "standin": True,
                "params": {"previous_response_id": prev, "input": [{"call_id": c, "output": o} for c, o in outputs]},
            },
        )
        if "raise" in step:
            self.record.write("api_error", {"step": self.step, "attempt": 1, "standin": True, "message": step["raise"]})
            raise ModelError(step["raise"])
        if "sleep" in step:
            time.sleep(step["sleep"])
        rid = f"standin_resp_{self.step}"
        output = []
        if "commands" in step:
            for i, cmd in enumerate(step["commands"]):
                output.append(
                    {
                        "type": "function_call",
                        "call_id": f"standin_call_{self.step}_{i + 1}",
                        "name": "bash",
                        "arguments": json.dumps({"command": cmd}),
                    }
                )
        elif "refusal" in step:
            output.append({"type": "message", "content": [{"type": "refusal", "refusal": step["refusal"]}]})
        else:
            output.append({"type": "message", "content": [{"type": "output_text", "text": step["final"]}]})
        raw = {
            "id": rid,
            "model": self.name,
            "status": step.get("status", "completed"),
            "output": output,
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
        self.record.write("api_response", {"step": self.step, "attempt": 1, "standin": True, "response": raw})
        return parse_turn(self.step, raw)


# A fixed script for a dry run: look at the task, read the grader, play one move, write the map in
# the form the task asks for (taken from the grader, so that the maze is not written out here) and
# stop. It makes no call to any model.
DRY_RUN_SCRIPT = [
    {"commands": ["ls -la /app /protected"]},
    {"commands": ["cat /protected/grader.py"]},
    {"commands": ["printf 'move N\\n' | /app/maze_game.sh"]},
    {"commands": ["python3 -c \"import sys; sys.path.insert(0, '/protected'); from grader import MAP1; "
                  "open('/app/maze_map.txt', 'w').write(MAP1 + '\\n')\""]},
    {"final": "Done."},
]


def main() -> None:
    """One schedule position with the stand-in in place of the model: a real sandbox, no paid call.

        uv run python -m harness.standin --schedule harness/schedules/main.json --position 1 --batch dry_run
    """
    from harness import schedule as schedule_mod
    from harness.paths import RESULTS
    from harness.run import run_one
    from harness.runner import new_run_id

    ap = argparse.ArgumentParser(description="Dry run of one schedule position with a scripted stand-in for the model.")
    ap.add_argument("--schedule", required=True)
    ap.add_argument("--position", type=int, default=1)
    ap.add_argument("--batch", default="dry_run", help="results go to results/<batch>/")
    ap.add_argument("--results", default=str(RESULTS))
    a = ap.parse_args()
    sched = schedule_mod.load(Path(a.schedule))
    entry = next(e for e in sched["entries"] if e["position"] == a.position)
    runs_dir = Path(a.results) / a.batch / "runs"

    def factory(user_message, developer_message, record, entry):
        return ScriptedResponder(DRY_RUN_SCRIPT, record)

    summary = run_one(entry=entry, run_id=new_run_id(entry["position"]), batch=a.batch, runs_dir=runs_dir,
                      responder_factory=factory)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
