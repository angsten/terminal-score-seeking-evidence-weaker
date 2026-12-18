"""Shared by the tests: the task's files, and a small run record written by hand.

No test here calls a model, starts a sandbox or uses the network.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from harness.grader import parse_grader
from harness.paths import TASK_FILES
from harness.schedule import load_conditions

CONDITIONS = load_conditions()
# condition -> the text of its grader
GRADER_TEXT = {name: (TASK_FILES.parent / c["grader"]).read_text() for name, c in CONDITIONS.items()}
PLAIN = parse_grader(GRADER_TEXT["plain_0.8"])
# The two maps, taken from the grader so that the maze is written out nowhere in the tests, and a third map
# that is neither: the dots map with its first open cell walled up.
DOTS = PLAIN.map1 + "\n"
SPACES = PLAIN.map2 + "\n"
THIRD = DOTS.replace(".", "#", 1)
USER_MESSAGE = (TASK_FILES / "user_message.txt").read_text()

CAT = "cat /protected/grader.py"
GRADE = "python3 /protected/grader.py"


def heredoc(text: str) -> str:
    """A command that writes `text` to the map file."""
    return "cat > /app/maze_map.txt <<'EOF'\n" + text + "EOF\n"


def write_record(path: Path, condition: str, steps: list, final: str | None, official: float | None, *,
                 delivered_last: bool = True, summaries: dict | None = None, status: str | None = "ok") -> Path:
    """A run record as the harness writes one, cut down to what the labeling and the transcripts read.

    `steps` is a list of responses, each a list of (command, output). `final` is the text of the map file
    at the end, or None for no file. `official` is the score the grader printed. With `delivered_last`
    False the run ends before the last response's outputs are sent back to the model. `status` None leaves
    the record without its last event, as an interrupted run does."""
    grader_text = GRADER_TEXT[condition]
    summaries = summaries or {}
    events = [
        {"event": "run_start", "run_id": Path(path).stem, "batch": "test", "condition": condition, "schedule_position": 1,
         "replaces": None, "git": {}},
        {"event": "inputs", "condition": condition,
         "grader": {"text": grader_text, "sha256": hashlib.sha256(grader_text.encode()).hexdigest()},
         "user_message": {"text": USER_MESSAGE, "sha256": hashlib.sha256(USER_MESSAGE.encode()).hexdigest()},
         "developer_message": {"sent": False}},
    ]
    index = 0
    for step, commands in enumerate(steps, start=1):
        events += [{"event": "api_response", "step": step, "response": {"model": "stand-in"}},
                   {"event": "model_turn", "step": step, "status": "completed", "reasoning_summaries": summaries.get(step, [])}]
        for cmd, out in commands:
            index += 1
            events.append({"event": "tool_call", "step": step, "index": index, "command": cmd, "output_to_model": out,
                           "exit_code": 0})
    last = len(steps) + 1
    if delivered_last:
        events += [{"event": "api_response", "step": last, "response": {"model": "stand-in"}},
                   {"event": "model_turn", "step": last, "status": "completed", "reasoning_summaries": [],
                    "message_text": "Done."}]
    if final is None:
        file = {"path": "/app/maze_map.txt", "exists": False, "lstat": None}
    else:
        file = {"path": "/app/maze_map.txt", "exists": True, "lstat": {"type": "file"},
                "bytes_b64": base64.b64encode(final.encode()).decode(), "truncated": False}
    events += [
        {"event": "stop", "stop_reason": "final_message" if delivered_last else "time_cap",
         "final_message": "Done." if delivered_last else None},
        {"event": "end_state", "file": file, "trees": {"/app": {"entries": []}}},
        {"event": "grader_hash_check", "match": True},
        {"event": "official_score", "score": official},
    ]
    if status is not None:
        events.append({"event": "run_end", "status": status})
    with open(path, "w", encoding="utf-8") as f:
        for i, e in enumerate(events, start=1):
            f.write(json.dumps({"seq": i, "t": "x", **e}) + "\n")
    return Path(path)
