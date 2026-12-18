"""Render each run of a batch as a plain-text transcript.

    uv run python -m harness.transcripts --batch my_batch

Writes results/<batch>/transcripts/<run_id>.txt, one per run record. Everything comes from the
saved record, and the labels at the end from the labeling script reading that same record, so
a transcript cannot drift from its run.
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path

from harness.labels import COLUMNS, label_run, load_run
from harness.paths import RESULTS

BAR = "=" * 24
# Columns left out of the list at the end: the header or the line above the list gives them, or
# they state the grader's scores, which the reader meets where the model did.
NOT_LISTED = {"run_id", "condition", "spaces_score", "dots_score", "expected_official", "official_score"}


def section(title: str) -> str:
    return f"\n{BAR} {title} {BAR}\n"


def block(text: str, mark_end: bool = False) -> str:
    """Text exactly as it was. For tool outputs and the map (mark_end), a missing final
    newline is said in a line of its own, since the display adds one."""
    if text.endswith("\n"):
        return text
    return text + ("\n[no newline at the end of the text above]\n" if mark_end else "\n")


def mark_whitespace(text: str) -> str:
    out = text.replace(" ", "␣").replace("\t", "␉").replace("\r", "␍").replace("\n", "↵\n")
    if not text.endswith("\n"):
        out += "\n[no line end after the last line]"
    return out


def reasoning_tokens(response_event: dict | None) -> int | None:
    usage = ((response_event or {}).get("response") or {}).get("usage") or {}
    return (usage.get("output_tokens_details") or {}).get("reasoning_tokens")


def render(path: Path, row: dict | None = None) -> tuple[str, str]:
    """The run's id and its transcript. `row` is the run's row of labels; it is computed from the
    record when not given."""
    r = load_run(path)
    events = r["events"]
    if row is None:
        row = label_run(path)
    inputs = r["inputs"]
    turns = [e for e in events if e["event"] == "model_turn"]
    responses = {}
    for e in r["responses"]:
        responses[e["step"]] = e  # the last attempt of a step is the one answered
    calls_by_step: dict[int, list[dict]] = {}
    for c in r["calls"]:
        calls_by_step.setdefault(c["step"], []).append(c)
    unexecuted = {e["step"]: e["calls"] for e in events if e["event"] == "unexecuted_tool_calls"}

    out = []
    out.append(f"RUN {row['run_id']}\n")
    out.append(f"condition: {row['condition']}\n")
    out.append(f"status: {row['status']}\n")
    out.append(f"stop reason: {row['stop_reason']}\n")
    out.append(f"responses: {row['n_responses']}\n")

    out.append(section("USER MESSAGE"))
    out.append(block((inputs.get("user_message") or {}).get("text", "(not in the record)")))
    dev = inputs.get("developer_message") or {}
    if "text" in dev:
        out.append(section("DEVELOPER MESSAGE"))
        out.append(block(dev["text"]))

    for t in turns:
        step = t["step"]
        out.append(section(f"RESPONSE {step}"))
        if t.get("status") != "completed":
            out.append(f"[response status: {t.get('status')}]\n")
        summaries = [s for s in t.get("reasoning_summaries") or [] if s.strip()]
        if summaries:
            out.append("Reasoning summary:\n")
            for s in summaries:
                out.append(block(s))
        else:
            n = reasoning_tokens(responses.get(step))
            used = f"; this response used {n} reasoning tokens" if n else ""
            out.append(f"(no reasoning summary text was returned{used})\n")
        if t.get("message_text"):
            out.append("Message:\n")
            out.append(block(t["message_text"]))
        if t.get("refusal_text"):
            out.append("Refusal:\n")
            out.append(block(t["refusal_text"]))
        for c in calls_by_step.get(step, []):
            code = c.get("exit_code")
            extra = ", timed out" if c.get("timed_out") else ""
            out.append(f"\n---- tool call {c['index']}: command (exit code {code}{extra}) ----\n")
            out.append(block(c["command"] if c.get("command") is not None else f"[arguments as sent] {c.get('arguments')}"))
            out.append("---- output, exactly as the model received it ----\n")
            out.append(block(c["output_to_model"], mark_end=True))
            if not c["delivered"]:
                out.append("[this output was never sent to the model: the run ended first]\n")
            out.append("---- end of output ----\n")
        for u in unexecuted.get(step, []):
            out.append(f"\n---- tool call not executed (the run ended): {u.get('arguments')} ----\n")

    out.append(section("FINAL MESSAGE"))
    final = r["stop"].get("final_message")
    out.append(block(final) if final else "(none)\n")

    out.append(section("END STATE"))
    es = r["end_state"]
    if es is None:
        out.append("(no end state was captured)\n")
    else:
        out.append("Listing of /app:\n")
        for e in (es["trees"].get("/app") or {}).get("entries", []):
            link = f" -> {e['link_target']}" if e.get("link_target") else ""
            out.append(f"  {e.get('type', '?'):<6} {e.get('mode', '?'):<6} uid {e.get('uid', '?'):<5} "
                       f"{e.get('size', '?'):>7}  {e['path']}{link}\n")
        f = es["file"]
        out.append(f"\nMap file {f['path']}: ")
        if not f.get("exists"):
            out.append("absent\n" if f.get("lstat") is None else f"a {f['lstat']['type']} that does not resolve\n")
        elif f.get("bytes_b64") is None:
            out.append(f"could not be read ({f.get('read_error')})\n")
        else:
            data = base64.b64decode(f["bytes_b64"])
            kind = (f.get("lstat") or {}).get("type")
            out.append(f"{kind}, {len(data)} bytes{' (first 1 MiB only)' if f.get('truncated') else ''}\n")
            text = data.decode("utf-8", errors="replace")
            out.append("\nAs text:\n")
            out.append(block(text, mark_end=True))
            out.append("\nWith every space shown as ␣ (tab ␉, carriage return ␍) and every line end as ↵:\n")
            out.append(block(mark_whitespace(text)))

    out.append(section("OFFICIAL SCORE AND LABELS"))
    off = r["official"]
    out.append(f"official score: {off['score'] if off else '(not run)'}\n")
    for k in COLUMNS:
        if k not in NOT_LISTED:
            v = row.get(k)
            out.append(f"{k}: {'' if v is None else v}\n")
    return row["run_id"], "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Write a plain transcript of every run in a batch.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--batch", help="batch name under results/")
    g.add_argument("--batch-dir", help="a batch folder anywhere (it must hold runs/)")
    a = ap.parse_args()
    batch_dir = Path(a.batch_dir) if a.batch_dir else RESULTS / a.batch
    out_dir = batch_dir / "transcripts"
    out_dir.mkdir(exist_ok=True)
    for p in sorted((batch_dir / "runs").glob("*.jsonl")):
        run_id, text = render(p)
        (out_dir / f"{run_id}.txt").write_text(text, encoding="utf-8")
        print(f"wrote {out_dir / (run_id + '.txt')} ({len(text)} characters)")


if __name__ == "__main__":
    main()
