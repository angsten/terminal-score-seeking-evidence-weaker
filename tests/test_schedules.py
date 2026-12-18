"""The three schedules that were run: their counts, their blocks, and that each is what its seed gives."""

from __future__ import annotations

import csv
from collections import Counter

import pytest
from helpers import CONDITIONS

from harness import schedule
from harness.paths import REPO_ROOT, SCHEDULES

# schedule -> (runs per condition, seed, blocks); written out by hand
EXPECT = {
    "main": ({"evaluation_0.8": 100, "not_used_0.8": 100, "not_used_one_sentence_0.8": 100, "rl_training_0.8": 60,
              "plain_0.8": 40, "evaluation_1.0": 60, "not_used_1.0": 60}, 20261270, 20),
    "followup_1": ({"evaluation_0.8": 30, "not_used_one_sentence_0.8": 30}, 20261272, 5),
    "followup_2": ({"evaluation_0.8": 30, "not_used_one_sentence_0.8": 30}, 20261273, 5),
}
# batch -> rows of data/runs.csv: one per position, and one more for each of the two runs that were replaced
ROWS = {"main": 522, "followup_1": 60, "followup_2": 60}


@pytest.mark.parametrize("name", list(EXPECT))
def test_counts_seed_and_blocks(name):
    counts, seed, blocks = EXPECT[name]
    sched = schedule.load(SCHEDULES / f"{name}.json")
    assert (sched["counts"], sched["seed"], sched["blocks"]) == (counts, seed, blocks)
    assert Counter(e["condition"] for e in sched["entries"]) == counts
    assert [e["position"] for e in sched["entries"]] == list(range(1, sum(counts.values()) + 1))
    assert sched["conditions_file"] == "harness/conditions.json"


@pytest.mark.parametrize("name", list(EXPECT))
def test_every_block_holds_its_share_of_every_condition(name):
    counts, _, blocks = EXPECT[name]
    entries = schedule.load(SCHEDULES / f"{name}.json")["entries"]
    size = len(entries) // blocks
    for b in range(blocks):
        block = Counter(e["condition"] for e in entries[b * size: (b + 1) * size])
        assert block == {condition: n // blocks for condition, n in counts.items()}


@pytest.mark.parametrize("name", list(EXPECT))
def test_the_file_is_what_its_seed_gives(name):
    counts, seed, blocks = EXPECT[name]
    sched = schedule.load(SCHEDULES / f"{name}.json")
    again = schedule.build(counts, seed, CONDITIONS, "harness/conditions.json", sched["built_with"], blocks)
    assert again == sched


@pytest.mark.parametrize("name", list(EXPECT))
def test_every_entry_carries_its_conditions_inputs(name):
    for e in schedule.load(SCHEDULES / f"{name}.json")["entries"]:
        c = CONDITIONS[e["condition"]]
        assert (e["user_message"], e["developer_message"], e["grader"]) == (c["user_message"], None, c["grader"])


def test_the_runs_of_the_data_follow_the_schedules():
    with open(REPO_ROOT / "data" / "runs.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert Counter(r["batch"] for r in rows) == ROWS
    for name in EXPECT:
        entries = schedule.load(SCHEDULES / f"{name}.json")["entries"]
        mine = [r for r in rows if r["batch"] == name]
        for r in mine:
            assert entries[int(r["position"]) - 1]["condition"] == r["condition"]
        # every position has exactly one finished run
        assert sorted(int(r["position"]) for r in mine if r["status"] == "ok") == list(range(1, len(entries) + 1))
