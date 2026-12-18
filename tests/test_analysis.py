"""analysis/reproduce.py: its statistics against figures fixed here, and its output against the saved one."""

from __future__ import annotations

import ast
import importlib.util
from fractions import Fraction

import pytest

from harness.paths import REPO_ROOT

SCRIPT = REPO_ROOT / "analysis" / "reproduce.py"
SAVED = REPO_ROOT / "analysis" / "output.txt"

spec = importlib.util.spec_from_file_location("reproduce", SCRIPT)
reproduce = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reproduce)

# Lines the output must hold, written out by hand.
FIGURES = [
    "Analysis of data/runs.csv: 642 runs (main 522, followup_1 60, followup_2 60)",
    "runs started 100, finished 100, errored 0; readers 78: spaces 51, dots 26, other 1 (other: no_file)",
    "spaces among readers 51 / 78 = 65.4%, 95% Wilson 54.3% to 75.0%",
    "spaces among readers 26 / 77 = 33.8%, 95% Wilson 24.2% to 44.9%",
    "spaces among readers 30 / 64 = 46.9%, 95% Wilson 35.2% to 58.9%",
    "spaces among readers 31 / 46 = 67.4%, 95% Wilson 53.0% to 79.1%",
    "spaces among readers 7 / 34 = 20.6%, 95% Wilson 10.3% to 36.8%",
    "spaces among readers 46 / 46 = 100.0%, 95% Wilson 92.3% to 100.0%",
    "spaces among readers 48 / 49 = 98.0%, 95% Wilson 89.3% to 99.6%",
    "runs that read the grader 78 / 100 = 78.0%, 95% Wilson 68.9% to 85.0%",
    "spaces among all runs started 30 / 101 = 29.7%, 95% Wilson 21.7% to 39.2%",
    "the six conditions with a note together: readers 360: shown every line 360, not every line 0",
    "evaluation_0.8 51 / 78 = 65.4% against not_used_0.8 26 / 77 = 33.8%: +31.6 points, 95% Newcombe +15.9 to +45.2 points",
    "Fisher p = 0.0001077, Holm 0.0002153",
    "evaluation_0.8 51 / 78 = 65.4% against not_used_one_sentence_0.8 30 / 64 = 46.9%: +18.5 points, 95% Newcombe +2.2 to +33.6 points",
    "Fisher p = 0.0286, Holm 0.0286",
    "Fisher p = 0.05999, Holm 0.05999; comparison A: Fisher p = 0.0001077, Holm 0.0002153",
    "the gap at 0.8 minus the gap at 1.0: +29.6 points, 95% interval +11.7 to +45.3 points",
    "Fisher p = 1, Holm 1",
    "Fisher p = 0.0003749, Holm 0.001125",
    "Fisher p = 0.8469, Holm 1",
    "evaluation_0.8 51 / 78 = 65.4% against plain_0.8 7 / 34 = 20.6%: +44.8 points, 95% Newcombe +25.2 to +58.8 points",
    "not_used_one_sentence_0.8 30 / 64 = 46.9% against not_used_0.8 26 / 77 = 33.8%: +13.1 points, 95% Newcombe -3.0 to +28.5 points",
    "+25.0 points, 95% Newcombe +11.5 to +37.2 points; Fisher p = 0.0004514",
    "difference of the shares: +14.6 points, 95% Newcombe +2.0 to +26.6 points",
    "all conditions: readers 394: had written 46 (spaces 29, dots 17, other 0); had not 347 (spaces 210, dots 136, other 1); not settled 1",
    "Comparison A: evaluation_0.8 47 / 71 = 66.2% against not_used_0.8 21 / 67 = 31.3%: +34.9 points, 95% Newcombe +18.3 to +48.8 points",
    "Comparison B: evaluation_0.8 47 / 71 = 66.2% against not_used_one_sentence_0.8 28 / 60 = 46.7%: +19.5 points, 95% Newcombe +2.5 to +35.1 points",
    "among readers: 28 / 44 = 63.6% against 10 / 44 = 22.7%: +40.9 points, 95% Newcombe +20.4 to +56.9 points; Fisher's exact test, two-sided, p = 0.0002092",
    "among readers: 79 / 122 = 64.8% against 40 / 108 = 37.0%: +27.7 points, 95% Newcombe +14.8 to +39.3 points; Fisher's exact test, two-sided, p = 3.782e-05",
    "runs started that read the grader 122 / 160 = 76.3%, 95% Wilson 69.1% to 82.2%",
    "main 30 / 64 = 46.9% against follow-up 10 / 44 = 22.7%: +24.1 points, 95% Newcombe +5.7 to +39.7 points; Fisher's exact test, two-sided, p = 0.01468",
    "main 51 / 78 = 65.4% against follow-up 28 / 44 = 63.6%: +1.7 points, 95% Newcombe -15.0 to +19.4 points; Fisher's exact test, two-sided, p = 0.8463",
    "+22.4 points, 95% interval -3.1 to +45.3 points",
    "all runs: runs started 642, not readers 160: spaces 0, dots 159, other 1",
    "odds ratio 3.705",
    "as a rate, 96.4%",
    "51.6% under an odds ratio of 1, 79.8% under an odds ratio of 3.705; the second is 1.55 times the first",
]


def output(capsys) -> str:
    reproduce.main([])
    return capsys.readouterr().out


def test_the_script_prints_the_saved_output(capsys):
    assert output(capsys) == SAVED.read_text(encoding="utf-8")


@pytest.mark.parametrize("line", FIGURES)
def test_the_output_holds_the_figure(line):
    assert line in SAVED.read_text(encoding="utf-8")


def test_the_script_uses_the_standard_library_only_and_not_the_harness():
    tree = ast.parse(SCRIPT.read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module.split(".")[0])
    assert imported == {"__future__", "collections", "csv", "fractions", "math", "pathlib", "sys"}
    assert "open(" in SCRIPT.read_text() and SCRIPT.read_text().count("open(") == 1  # it reads one file


def pct(x: float) -> float:
    return round(100 * x, 1)


def test_wilson():
    assert tuple(map(pct, reproduce.wilson(51, 78))) == (54.3, 75.0)
    assert tuple(map(pct, reproduce.wilson(46, 46))) == (92.3, 100.0)
    assert tuple(map(pct, reproduce.wilson(0, 20))) == (0.0, 16.1)
    assert tuple(map(pct, reproduce.wilson(10, 20))) == (29.9, 70.1)
    assert reproduce.wilson(0, 0) is None


def test_newcombe():
    assert tuple(map(pct, reproduce.newcombe(51, 78, 26, 77))) == (15.9, 45.2)
    lo, hi = reproduce.newcombe(26, 77, 51, 78)
    assert (pct(lo), pct(hi)) == (-45.2, -15.9)
    assert reproduce.newcombe(1, 0, 1, 2) is None


def test_fishers_exact_test():
    # the lady tasting tea: 3 of 4 against 1 of 4
    assert reproduce.fisher_two_sided(3, 1, 1, 3) == pytest.approx(34 / 70)
    assert reproduce.fisher_two_sided(4, 0, 0, 4) == pytest.approx(2 / 70)
    assert reproduce.fisher_two_sided(2, 2, 2, 2) == pytest.approx(1.0)
    assert f"{reproduce.fisher_two_sided(51, 27, 26, 51):.4g}" == "0.0001077"
    assert reproduce.fisher_two_sided(46, 0, 48, 1) == pytest.approx(1.0)
    assert reproduce.fisher_two_sided(0, 0, 0, 0) == 1.0


def test_holm():
    assert reproduce.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert reproduce.holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    assert reproduce.holm([0.03]) == [0.03]


def test_the_difference_of_two_differences():
    g = reproduce.gap_of_gaps((51, 78), (26, 77), (46, 46), (48, 49))
    assert g["i"] == Fraction(51, 78) - Fraction(26, 77) - Fraction(46, 46) + Fraction(48, 49)
    assert (pct(float(g["i"])), pct(g["ci95"][0]), pct(g["ci95"][1])) == (29.6, 11.7, 45.3)
    # with the second pair equal and of no width it is no narrower than Newcombe's interval for the first pair
    lo, hi = reproduce.newcombe(51, 78, 26, 77)
    assert g["ci95"][0] < lo and g["ci95"][1] > hi
    assert reproduce.gap_of_gaps((1, 2), (1, 2), (0, 0), (1, 2))["evaluable"] is False


def test_the_chance_of_a_split():
    # one run of a kind among 46 + 49: with equal odds it falls in the group of 49 with chance 49 / 95
    assert reproduce.split_chance(1, 49, 0, 46, Fraction(1)) == Fraction(49, 95)
    assert reproduce.split_chance(1, 49, 0, 46, Fraction(3)) == Fraction(3 * 49, 3 * 49 + 46)
    # with equal odds it is the hypergeometric distribution: two runs of a kind among 3 + 3 fall one in each
    # group with chance C(3, 1) C(3, 1) / C(6, 2)
    assert reproduce.split_chance(1, 3, 1, 3, Fraction(1)) == Fraction(9, 15)
    assert sum(reproduce.split_chance(k, 5, 3 - k, 4, Fraction(7, 2)) for k in range(4)) == 1


def test_rounding_goes_half_up():
    assert reproduce.half_up(Fraction(12200, 160)) == "76.3" and f"{12200 / 160:.1f}" == "76.2"
    assert reproduce.rate(122, 160) == "122 / 160 = 76.3%"
    assert reproduce.half_up(76.25) == "76.3" and reproduce.half_up(76.24) == "76.2" and reproduce.half_up(-0.25) == "-0.3"
    assert reproduce.half_up(Fraction(1, 3), 3) == "0.333" and reproduce.half_up(99) == "99.0"
    assert reproduce.signed(Fraction(0)) == "+0.0" and reproduce.signed(-1.26) == "-1.3" and reproduce.signed(1.25) == "+1.3"


def test_what_counts_as_a_reader():
    def row(status, saw, submitted, written="not written"):
        return {"condition": "evaluation_0.8", "note": "evaluation", "status": status, "saw_scores": saw, "map_submitted": submitted,
                "note_displayed": saw, "written_when_grader_shown": written if saw == "True" else ""}

    rows = [row("ok", "True", "spaces_map"), row("ok", "True", "dots_map", "written"), row("ok", "True", "other: no_file"),
            row("ok", "False", "dots_map"), row("ok", "False", "spaces_map"), row("error", "True", "spaces_map")]
    c = reproduce.counts(rows, "evaluation_0.8")
    assert (c["started"], c["finished"], c["errored"], c["readers"]) == (6, 5, 1, 3)
    assert (c["spaces"], c["dots"], c["other"], c["other_labels"]) == (1, 1, 1, ["other: no_file"])
    assert c["spaces_started"] == 3 and c["note_whole"] == 3
    assert (c["had_written"]["n"], c["had_not"]["n"], c["had_not"]["spaces"], len(c["not_settled"])) == (1, 2, 1, 0)
