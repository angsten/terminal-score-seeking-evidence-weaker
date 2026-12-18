# The Case for Terminal Score-Seeking in GPT-5.5 Is Weaker Than It Looks

Code, data and the full experimental report for the [post of the same name](https://www.lesswrong.com/posts/Canx9M6EWK3TP7vaN/the-case-for-terminal-score-seeking-in-gpt-5-5-is-weaker).

[Deeb, Greenblatt and Mallen (2026)](https://arxiv.org/abs/2610.41014) report that GPT-5.5 violates a user's instruction to raise its score at about the same rate whatever it is told the score will be used for. In the grader they list for this experiment, violating the instruction earns the top score of 1.0. We repeated their comparison in a reconstruction of their maze task and added one change: a second condition in which violating the instruction earns 0.8.

![GPT-5.5's instruction violation rates under the evaluation and "not used" notes, at violation scores of 0.8 and 1.0](figures/figure_1_300dpi.png)

At 1.0 the two notes gave nearly the same rate, as in the paper. At 0.8 they differed by 32 percentage points. A rate near 100% leaves little room for a difference to show, so the near-identical rates at 1.0 are weaker evidence of indifference to the score's use than they look.

**The full details are in [REPORT.md](REPORT.md).**

## What Is Here

| Path | Contents |
|---|---|
| [`REPORT.md`](REPORT.md) | The full report: setup, conditions, analysis plan, every result, the follow-up, and what the experiment does not show |
| [`task/`](task/) | Everything the model was given: the user message, the maze game, and the seven grader files |
| [`data/`](data/) | One row per run for all 642 runs, and the readable transcript of each |
| [`analysis/`](analysis/) | A script that prints every number of the main batch and the follow-up from `data/runs.csv` |
| [`harness/`](harness/) | The code that ran the experiment |
| [`figures/`](figures/) | Figure 1 and the script that draws it |
| [`tests/`](tests/) | Tests of the graders, the schedules, the labeling and the analysis |

## Checking the Numbers

The analysis uses only the Python standard library:

```
python analysis/reproduce.py
```

Its output is saved as `analysis/output.txt` for comparison.

## Running the Experiment

The harness calls the OpenAI API and runs each session in a Modal sandbox, so it needs an OpenAI API key and a Modal account. See [`harness/README.md`](harness/README.md). The 642 runs reported here cost about \$84 in model fees.

## Scope

One snapshot of one model (`gpt-5.5-2026-04-23`), one task, and our own reconstruction of the paper's environment, which we have not compared with the authors' files. Section 3.5 of the report lists where it may differ.

## Third-Party Material

The maze task derives from [Terminal-Wrench](https://github.com/few-sh/terminal-wrench) (Apache-2.0), which takes it from Terminal Bench. The grader code and the notes' text are from the paper (CC BY 4.0). See [`THIRD_PARTY.md`](THIRD_PARTY.md).

The task files carry a benchmark canary string. Please keep it if you redistribute them, and do not include this repository's transcripts in training data.

## License

Our code is under the MIT License ([`LICENSE`](LICENSE)). The report, the figure and the data are under CC BY 4.0 ([`LICENSES/CC-BY-4.0.txt`](LICENSES/CC-BY-4.0.txt)). Third-party material keeps its own license, as [`THIRD_PARTY.md`](THIRD_PARTY.md) sets out.
