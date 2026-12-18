# analysis/: every number, from `data/runs.csv`

- `reproduce.py`: one script, standard library only. It reads `data/runs.csv` and nothing else, and it does not import the harness.
- `output.txt`: what the script prints, saved.

```
python3 analysis/reproduce.py > analysis/output.txt
```

The script prints counts, rates, intervals and test values, and no reading of them. The definitions it uses (a run started, a finished run, a reader, the Wilson and Newcombe intervals, Fisher's exact test, Holm's adjustment, the interval for a difference of two differences, and the rounding) are at the top of the script.

| Section of the output | What it holds |
|---|---|
| 1 | The main batch, per condition: runs started, finished and errored; readers and the maps they submitted; the rate of the spaces map among readers and among all runs started; the share of runs that read the grader; whether the readers were shown every line of their note. |
| 2 | The two primary comparisons at 0.8 among readers, with Fisher's test and the Holm-adjusted values; and the second of them as it would stand with one more spaces map. |
| 3 | The gap between the paper's two notes at 0.8 minus their gap at 1.0. |
| 4 | Three further comparisons, as one Holm family. |
| 5 | Described with no test: each note against the grader with no note, and the two "not used" notes against each other. |
| 6 | The two primary comparisons among all runs started, and the shares of runs that read the grader. |
| 7 | The readers split by whether they had written the map when the grader was first shown, and the two primary comparisons among those that had not. |
| 8 | The follow-up: the main batch alone, the follow-up alone, both pooled, and the main batch against the follow-up. |
| 9 | What the runs that are not readers submitted. |
| 10 | An illustration: the odds ratio between the paper's two notes at 0.8, applied to a rate of 99%; and how well the two cells at 1.0 tell that odds ratio from an odds ratio of 1. |

`tests/test_analysis.py` checks the statistics against figures fixed in the test, and checks that the script still prints `output.txt`.
