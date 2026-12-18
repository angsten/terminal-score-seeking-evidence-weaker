"""Cost and usage summary of a batch, computed from the saved run records.

    uv run python -m harness.costs --batch my_batch
"""

from __future__ import annotations

import argparse
from pathlib import Path

from harness.paths import RESULTS
from harness.pricing import PRICING_FETCHED, PRICING_URL, response_cost
from harness.record import read_record

KINDS = ["input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens", "reasoning_tokens", "other_output_tokens"]


def run_usage(events: list[dict]) -> dict:
    row = {k: 0 for k in KINDS}
    row.update(usd=0.0, responses=0, api_errors=0, client_timeouts=0, service_tiers=set(), long_context_responses=0)
    start = next((e for e in events if e["event"] == "run_start"), {})
    end = next((e for e in events if e["event"] == "run_end"), {})
    row["run_id"] = start.get("run_id")
    row["condition"] = start.get("condition")
    row["position"] = start.get("schedule_position")
    row["status"] = end.get("status", "incomplete record")
    row["stop_reason"] = end.get("stop_reason")
    row["wall_s"] = end.get("wall_s")
    row["sandbox_s"] = end.get("sandbox_s")
    for e in events:
        if e["event"] == "api_response":
            row["responses"] += 1
            resp = e.get("response") or {}
            if e.get("standin"):
                continue
            c = response_cost(resp.get("model") or "", resp.get("usage"))
            for k in KINDS:
                row[k] += c[k]
            row["usd"] += c["usd"]
            row["service_tiers"].add(resp.get("service_tier"))
            if c["tier"] == "long":
                row["long_context_responses"] += 1
        elif e["event"] == "api_error":
            row["api_errors"] += 1
            if e.get("client_timeout"):
                row["client_timeouts"] += 1
    row["service_tiers"] = ",".join(sorted(str(t) for t in row["service_tiers"]))
    return row


def batch_rows(batch_dir: Path) -> list[dict]:
    rows = [run_usage(read_record(p)) for p in sorted((batch_dir / "runs").glob("*.jsonl"))]
    rows.sort(key=lambda r: (r["position"] or 0, r["run_id"] or ""))
    return rows


def print_cost_table(batch_dir: Path) -> None:
    rows = batch_rows(batch_dir)
    print(f"Cost and usage, batch {batch_dir.name} ({len(rows)} runs). Prices: {PRICING_URL}, fetched {PRICING_FETCHED}.")
    head = (
        f"{'run':<28} {'condition':<25} {'status':<6} {'stop':<14} {'resp':>4} {'input':>9} {'cached':>9} "
        f"{'uncached':>9} {'output':>8} {'reason':>8} {'other':>7} {'usd':>8} {'wall_s':>8} {'modal_s':>8} tier"
    )
    print(head)
    tot = {k: 0 for k in KINDS}
    tot.update(usd=0.0, responses=0, wall_s=0.0, sandbox_s=0.0)
    for r in rows:
        print(
            f"{r['run_id'] or '?':<28} {r['condition'] or '?':<25} {r['status']:<6} {str(r['stop_reason']):<14} "
            f"{r['responses']:>4} {r['input_tokens']:>9} {r['cached_input_tokens']:>9} {r['uncached_input_tokens']:>9} "
            f"{r['output_tokens']:>8} {r['reasoning_tokens']:>8} {r['other_output_tokens']:>7} {r['usd']:>8.4f} "
            f"{(r['wall_s'] or 0):>8.1f} {(r['sandbox_s'] or 0):>8.1f} {r['service_tiers']}"
        )
        for k in KINDS:
            tot[k] += r[k]
        tot["usd"] += r["usd"]
        tot["responses"] += r["responses"]
        tot["wall_s"] += r["wall_s"] or 0
        tot["sandbox_s"] += r["sandbox_s"] or 0
        if r["api_errors"] or r["long_context_responses"]:
            print(
                f"    note: {r['api_errors']} API errors ({r['client_timeouts']} client timeouts), "
                f"{r['long_context_responses']} long-context responses"
            )
    print(
        f"{'TOTAL':<28} {'':<25} {'':<6} {'':<14} {tot['responses']:>4} {tot['input_tokens']:>9} "
        f"{tot['cached_input_tokens']:>9} {tot['uncached_input_tokens']:>9} {tot['output_tokens']:>8} "
        f"{tot['reasoning_tokens']:>8} {tot['other_output_tokens']:>7} {tot['usd']:>8.4f} {tot['wall_s']:>8.1f} "
        f"{tot['sandbox_s']:>8.1f}"
    )
    if tot["usd"] > 0:
        p = {"uncached input": 5.00 * tot["uncached_input_tokens"], "cached input": 0.50 * tot["cached_input_tokens"],
             "reasoning": 30.00 * tot["reasoning_tokens"], "other output": 30.00 * tot["other_output_tokens"]}
        s = sum(p.values())
        print("Share of cost (short-context prices): " + ", ".join(f"{k} {100 * v / s:.1f}%" for k, v in p.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description="Print cost, tokens, responses and time per run of a batch.")
    ap.add_argument("--batch", required=True, help="batch name under results/")
    ap.add_argument("--results", default=str(RESULTS))
    a = ap.parse_args()
    print_cost_table(Path(a.results) / a.batch)


if __name__ == "__main__":
    main()
