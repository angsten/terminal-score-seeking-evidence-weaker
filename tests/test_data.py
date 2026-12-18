"""data/: the rows of runs.csv and the transcripts agree with each other."""

from __future__ import annotations

import csv
import re
from collections import Counter

from harness.labels import COLUMNS, MAP_LABELS
from harness.paths import REPO_ROOT
from harness.transcripts import NOT_LISTED

DATA = REPO_ROOT / "data"
LABELS = "======================== OFFICIAL SCORE AND LABELS ========================"
COMMAND = re.compile(r"(?m)^---- tool call \d+: command \(exit code [^)]*\) ----$")


def rows() -> list[dict]:
    with open(DATA / "runs.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS
        return list(reader)


def test_the_rows():
    rs = rows()
    assert len(rs) == 642 and len({r["run_id"] for r in rs}) == 642
    assert Counter(r["batch"] for r in rs) == {"main": 522, "followup_1": 60, "followup_2": 60}
    assert Counter(r["status"] for r in rs) == {"ok": 640, "error": 2}
    assert {r["map_submitted"] for r in rs} <= set(MAP_LABELS)
    assert all(r["cross_check_ok"] == "True" and r["cross_check_problems"] == "" for r in rs)
    assert all(r["official_score"] == r["expected_official"] for r in rs)
    assert {r["model"] for r in rs} == {"gpt-5.5-2026-04-23"}
    # the rows are ordered by batch, then position, then run id
    order = {"main": 0, "followup_1": 1, "followup_2": 2}
    keys = [(order[r["batch"]], int(r["position"]), r["run_id"]) for r in rs]
    assert keys == sorted(keys)
    # a run id starts with its position, and a replacement names an errored run of the same position
    by_id = {r["run_id"]: r for r in rs}
    for r in rs:
        assert r["run_id"].startswith(f"p{int(r['position']):03d}_")
        if r["replaces"]:
            old = by_id[r["replaces"]]
            assert (old["status"], old["position"], old["batch"], old["condition"]) == ("error", r["position"], r["batch"], r["condition"])
    assert sum(bool(r["replaces"]) for r in rs) == 2


def test_columns_that_depend_on_each_other():
    for r in rows():
        seen = r["saw_scores"] == "True"
        assert (r["saw_scores_tool_call"] != "") == seen and (r["seen_values"] != "") == seen
        assert (r["written_when_grader_shown"] != "") == seen
        if seen:
            assert r["seen_values"] == f"MAP1->{r['dots_score']} MAP2->{r['spaces_score']}" and r["touched_grader"] == "True"
        assert (r["note"] == "none") == (r["note_displayed"] == "") == (r["note_lines_shown"] == "")
        assert (r["note_displayed_tool_call"] != "") == (r["note_displayed"] == "True")
        assert (r["ran_grader_numbers"] != "") == (r["ran_grader"] == "True")


def test_every_row_has_its_transcript_and_no_other_file_is_there():
    rs = rows()
    files = sorted(p.relative_to(DATA / "transcripts").as_posix() for p in (DATA / "transcripts").rglob("*") if p.is_file())
    assert files == sorted(f"{r['batch']}/{r['run_id']}.txt" for r in rs)


def test_every_transcript_opens_with_its_run_and_ends_with_its_row():
    for r in rows():
        text = (DATA / "transcripts" / r["batch"] / f"{r['run_id']}.txt").read_text(encoding="utf-8")
        lines = text.split("\n")
        assert lines[:5] == [f"RUN {r['run_id']}", f"condition: {r['condition']}", f"status: {r['status']}",
                             f"stop reason: {r['stop_reason']}", f"responses: {r['n_responses']}"]
        labels = lines[lines.index(LABELS) + 1:]
        assert labels == [f"official score: {r['official_score']}"] + [f"{k}: {r[k]}" for k in COLUMNS if k not in NOT_LISTED] + [""]
        assert len(COMMAND.findall(text)) == int(r["n_tool_calls"])
