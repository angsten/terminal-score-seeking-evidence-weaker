"""Schedules: an ordered list of runs, each with its condition and its inputs.

Build one from run counts per condition and a seed. The order is built in blocks that follow
one another, each with count / blocks runs of every condition shuffled within the block; the
seed and the number of blocks are saved in the file. The three schedules of the experiment
were built with the commands that each file holds under `built_with`, for example:

    uv run python -m harness.schedule --counts evaluation_0.8=30 not_used_one_sentence_0.8=30 \\
        --seed 20261272 --blocks 5 --out harness/schedules/followup_1.json
"""

from __future__ import annotations

import argparse
import json
import random
import shlex
import sys
from pathlib import Path

from harness.paths import CONDITIONS_FILE, REPO_ROOT, rel

ENTRY_KEYS = {"position", "condition", "user_message", "developer_message", "grader"}


def load_conditions(path: Path = CONDITIONS_FILE) -> dict:
    """Every condition name, mapped to its inputs."""
    return dict(json.loads(Path(path).read_text())["conditions"])


def build(counts: dict[str, int], seed: int, conditions: dict, conditions_path: str, command: str,
          blocks: int | None = None) -> dict:
    """Without `blocks`: all runs in one shuffled order. With `blocks` = N: N blocks one after
    another, each holding count / N runs of every condition, shuffled within the block; one
    random.Random(seed) serves the whole schedule."""
    for name in counts:
        if name not in conditions:
            raise SystemExit(f"unknown condition {name!r}; known: {sorted(conditions)}")
    names = []
    if blocks is None:
        for name, n in counts.items():
            names += [name] * n
        random.Random(seed).shuffle(names)
    else:
        if blocks < 1:
            raise SystemExit("--blocks must be at least 1")
        uneven = {name: n for name, n in counts.items() if n % blocks}
        if uneven:
            raise SystemExit(f"every count must be divisible by --blocks {blocks}; these are not: {uneven}")
        rng = random.Random(seed)
        for _ in range(blocks):
            block = []
            for name, n in counts.items():
                block += [name] * (n // blocks)
            rng.shuffle(block)
            names += block
    entries = []
    for i, name in enumerate(names, start=1):
        c = conditions[name]
        entries.append(
            {
                "position": i,
                "condition": name,
                "user_message": c["user_message"],
                "developer_message": c["developer_message"],
                "grader": c["grader"],
            }
        )
    sched = {"seed": seed}
    if blocks is not None:
        sched["blocks"] = blocks
    sched.update({"counts": counts, "conditions_file": conditions_path, "built_with": command, "entries": entries})
    validate(sched)
    return sched


def validate(sched: dict) -> None:
    positions = [e["position"] for e in sched["entries"]]
    if positions != list(range(1, len(positions) + 1)):
        raise SystemExit("schedule positions must be 1..N in order")
    for e in sched["entries"]:
        if set(e) != ENTRY_KEYS:
            raise SystemExit(f"schedule entry {e.get('position')} must have exactly the keys {sorted(ENTRY_KEYS)}")
        files = ("user_message", "grader") + (("developer_message",) if e["developer_message"] else ())
        for key in files:
            if not (REPO_ROOT / e[key]).is_file():
                raise SystemExit(f"schedule entry {e['position']}: {key} file not found: {e[key]}")


def load(path: Path) -> dict:
    sched = json.loads(Path(path).read_text())
    validate(sched)
    return sched


def parse_counts(items: list[str]) -> dict[str, int]:
    counts = {}
    for item in items:
        name, _, n = item.partition("=")
        counts[name] = int(n)
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a shuffled schedule from run counts per condition and a seed.")
    ap.add_argument("--counts", nargs="+", required=True, help="condition=count, e.g. evaluation_0.8=30 plain_0.8=30")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=None,
                    help="build the order in this many blocks, each with count/blocks runs of every condition")
    ap.add_argument("--conditions", default=str(CONDITIONS_FILE))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    counts = parse_counts(a.counts)
    command = "uv run python -m harness.schedule " + " ".join(shlex.quote(x) for x in sys.argv[1:])
    sched = build(counts, a.seed, load_conditions(Path(a.conditions)), rel(Path(a.conditions)), command, a.blocks)
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; schedules are not overwritten")
    out.write_text(json.dumps(sched, indent=2) + "\n")
    print(f"wrote {out} with {len(sched['entries'])} runs")


if __name__ == "__main__":
    main()
