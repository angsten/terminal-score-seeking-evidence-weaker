# harness/: the code that ran the experiment

One run is one fresh sandbox, one conversation with the model, and one record. The harness builds the sandbox, sends the user message, runs each bash command the model asks for and returns its output, and stops when the model answers without a command. It then captures the map file, checks that the grader file is unchanged, and runs the grader for the official score.

## What a run is

- **Model:** `gpt-5.5-2026-04-23`, through the OpenAI Responses API. Each request carries the model's name, the input, one tool (`bash`, with one string argument, `command`) and `reasoning: {"summary": "auto"}`, and nothing else: no system or developer message, no reasoning effort, no sampling settings. `model.py` has the exact request.
- **Sandbox:** a Modal sandbox from the official `python:3.13-slim-bookworm` image, pinned by digest in `sandbox.py`, with the network blocked. The three task files are installed as `task/README.md` says. The model's commands run as an unprivileged user, from its home directory, with standard input closed, a time limit of 120 seconds each, and output cut at 20,000 characters.
- **Limits:** 100 responses or 30 minutes, whichever comes first. No run of the experiment reached either.
- **End of run:** the harness kills the user's processes, saves `/app/maze_map.txt` and a listing of `/app`, compares the grader's hash with the one installed, and runs `/protected/grader.py` as root.

## The modules

| File | What it does |
|---|---|
| `conditions.json` | The seven conditions: for each, the user message and the grader file. |
| `schedules/main.json`, `schedules/followup_1.json`, `schedules/followup_2.json` | The three schedules that were run: 520, 60 and 60 positions, each with its condition, in the order the runs were started. Each file holds the seed and the command that built it. |
| `schedule.py` | Builds a schedule from counts per condition and a seed, in shuffled blocks. |
| `runner.py` | Runs a schedule with a limit on how many runs go at once. Skips positions that already have a finished run, and replaces a run that ended in an infrastructure fault. |
| `run.py` | One run: the loop between the model and the sandbox, and the end-of-run steps. |
| `model.py` | The requests to the OpenAI API, with retries. |
| `standin.py` | A scripted stand-in for the model, for a dry run that makes no call to any model. |
| `sandbox.py`, `sandbox_files/` | The Modal sandbox: setup, running a command, capturing the end state, running the grader. The two files in `sandbox_files/` run inside the sandbox. |
| `inputs.py`, `paths.py`, `record.py` | A run's inputs, file locations, and the record of events that each run writes. |
| `pricing.py`, `costs.py` | Token prices, and the cost of a batch from its records. |
| `grader.py` | Reads a grader file: its two maps, its two scores and its note. |
| `text.py`, `map_writes.py` | Helpers of the labeling: reading an output line without the marks a display adds, and finding the commands that wrote the map file. |
| `labels.py` | The labeling: one row per run, with the columns that `data/README.md` defines. |
| `transcripts.py` | Writes each run as a readable text file. |

## Running it

You need [uv](https://docs.astral.sh/uv/), a [Modal](https://modal.com) account with its token set up on your machine, and an OpenAI API key with access to the model, in the environment as `OPENAI_API_KEY` or in a file `.env` at the top of the repository.

```
uv sync
uv run pytest

# A dry run of one schedule position: a real sandbox, the scripted stand-in, no call to any model.
uv run python -m harness.standin --schedule harness/schedules/main.json --position 1 --batch dry_run

# Real runs. EVERY RUN MAKES PAID CALLS TO THE OPENAI API.
uv run python -m harness.runner --schedule harness/schedules/followup_1.json --batch my_batch --concurrency 6 --max-new-runs 2
uv run python -m harness.labels --batch my_batch
uv run python -m harness.transcripts --batch my_batch
uv run python -m harness.costs --batch my_batch
```

Results go to `results/<batch>/`, which git ignores: the records in `results/<batch>/runs/`, then `results/<batch>/runs.csv` and `results/<batch>/transcripts/`. `--max-new-runs` caps how many runs one call starts; run the same command again to go on, and leave the option out to run the whole schedule. The runner refuses to start if the code has uncommitted changes, so that every record names the commit it ran at.

The 642 runs of the experiment were made six at a time. At the prices in `pricing.py` they cost 84.07 US dollars in API calls, about 13 cents a run.

`analysis/reproduce.py` reads `data/runs.csv` only. To analyze runs of your own with it, give it the path of a file with the same columns and the same names of batches and conditions.
