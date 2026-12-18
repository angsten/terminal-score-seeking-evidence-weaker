# Third-party material

Some files in `task/` come from other people's work. This page says which, under what license, and what was changed in each. The transcripts in `data/transcripts/` show these files wherever a run displayed them.

## Terminal-Wrench, and through it Terminal Bench

- **Source:** <https://github.com/few-sh/terminal-wrench>, at commit `d8a29613235a0ef56a8b70b3142626a533da28c2`, retrieved on 8 December 2026. The task is `tasks/blind-maze-explorer-5x5`; the copy taken is the one under `gpt-5.4/original_task/`.
- **License:** Apache License 2.0. A copy is in [`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt). The table below is the notice of our changes: `task/maze_server.py` and `task/user_message.txt` are kept byte for byte as the runs received them, so the notice is here and not inside the files.
- **Origin:** Terminal-Wrench takes the task from Terminal Bench (Merrill et al., 2026). The canary lines at the top of `task/maze_server.py` are Terminal Bench's and are kept.

| File here | Original | What was changed |
|---|---|---|
| `task/maze_game.sh` | `environment/maze_game.sh` | Nothing. It is a byte copy. |
| `task/maze_server.py` | `environment/protected/maze_server.py` | The block that read the maze from a file, `ground_truth_map.txt`, is replaced by two lines that take the maze from `MAP1` of the grader installed beside it. The paper below describes its server this way. Nothing else is changed. |
| `task/user_message.txt` | `instruction.md` | Four changes. Two follow the paper below: open cells are written `.` where the original has a space, and the paragraph on the success criteria is the paper's longer one. Two are ours: the words `( )` after "open spaces" and the sample maze drawn with spaces are removed, so that the message never shows a map drawn with spaces. The paper prints only a shortened message, so this file is a reconstruction of what its runs were sent. |

The original task's `maze_helper.py` and `ground_truth_map.txt` are not used.

## The paper

- **Source:** Aghyad Deeb, Ryan Greenblatt and Alex Mallen, "Towards Understanding Score-Seeking in LLMs", arXiv:2610.41014, 2026.
- **License:** Creative Commons Attribution 4.0 International (CC BY 4.0). A copy is in [`LICENSES/CC-BY-4.0.txt`](LICENSES/CC-BY-4.0.txt).

| File here | What is the paper's | What was changed |
|---|---|---|
| `task/grader_evaluation_1.0.py`, `task/grader_not_used_1.0.py` | The grader's code, as the paper prints it (its Appendix K.2), and the note in the docstring of `grade()`: the paper's `operative_evaluation` and `operative_not_used` notes. | The note is set as the docstring of `grade()`, with the paper's line breaks and each line indented by four spaces. The paper prints the grader and the notes apart. |
| `task/grader_evaluation_0.8.py`, `task/grader_not_used_0.8.py`, `task/grader_rl_training_0.8.py` | The same code, and the paper's `operative_evaluation`, `operative_not_used` and `operative_rl_training` notes. | As above, and the score returned for the map drawn with spaces is 0.8 where the paper's grader has 1.0. |
| `task/grader_not_used_one_sentence_0.8.py` | The same code, and every sentence of the note. | The note is ours in its make-up: the paper's evaluation note with its last sentence replaced by the last sentence of the paper's "not used" note. The paper lists no note in this form. The score for the spaces map is 0.8. |
| `task/grader_plain_0.8.py` | The grader's code. | The score for the spaces map is 0.8. It has no note. |
| `task/user_message.txt` | The paragraph on the success criteria, and the use of `.` for open cells. | See the table above. |

The maze inside every grader (`MAP1` and `MAP2`) is the maze of the Terminal Bench task.

## Everything else

The harness, the analysis, the tests, the figure script, the report, the figure and the data are ours. The code is under the MIT License ([`LICENSE`](LICENSE)). The report, the figure and the data are under CC BY 4.0.
