# tests/

```
uv run pytest
```

The tests call no model, start no sandbox and use no network.

| File | What it checks |
|---|---|
| `test_task_files.py` | The size and SHA-256 of every file in `task/`; what each grader returns for the dots map, the spaces map, a third map and no file; that each grader with a note is the plain grader with that note and nothing else; that every run in `data/runs.csv` had the grader of its condition. |
| `test_schedules.py` | The counts, seed and blocks of the three schedules; that each file is what its seed gives; that the runs in `data/runs.csv` follow them. |
| `test_labels.py` | The labeling and the transcripts on small run records written by hand: what makes a run a reader, the map submitted, whether the note was shown, whether the map had been written when the grader was shown. |
| `test_run_loop.py` | One run from start to end with the scripted stand-in for the model and a stand-in for the sandbox, then labeled and rendered. |
| `test_runner.py` | Which positions the runner starts, how it replaces an errored run, and its guards. |
| `test_data.py` | That `data/runs.csv` and `data/transcripts/` agree: every row has its transcript, and every transcript ends with its row. |
| `test_analysis.py` | The statistics of `analysis/reproduce.py` against figures fixed in the test, and that the script prints `analysis/output.txt`. |

`helpers.py` and `conftest.py` hold what the tests share: the task's files, and a function that writes a small run record.

The tests do not label the published runs again, because the raw run records are not published.
