"""Escrow balance and receipt-log analytics CLI for Telegraph agents.

Summarizes:
  1. On-node escrow account balance (/v1/ledger/account/<address>)
  2. One or more *-receipts.jsonl logs: total spend, usable vs unusable asks,
     wasted spend, and per-provider reliability & cost-per-usable-answer.

Usage:
  python -m nat_telegraph.ledger --receipts results/*-receipts.jsonl
  python -m nat_telegraph.ledger --address 0x... --receipts examples/live-receipts-2026-12-01.jsonl
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import statistics
from pathlib import Path
from typing import Any

import httpx
from eth_account import Account

from .client import DEFAULT_NODE


def fetch_escrow_account(address: str, node: str = DEFAULT_NODE) -> dict[str, Any]:
    """Fetch escrow balance details for an EVM address from the Telegraph node."""
    url = f"{node.rstrip('/')}/v1/ledger/account/{address}"
    res = httpx.get(url, timeout=15)
    res.raise_for_status()
    return res.json()


def load_receipts(paths: list[str]) -> list[dict[str, Any]]:
    """Load JSONL receipt records from one or more file paths or glob patterns."""
    records: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for pattern in paths:
        matches = sorted(glob.glob(pattern)) or ([pattern] if Path(pattern).exists() else [])
        for fp in matches:
            resolved = str(Path(fp).resolve())
            if resolved in seen_files:
                continue
            seen_files.add(resolved)
            for line in Path(fp).read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    return records


def summarize_receipts(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute spend, usability, and per-provider metrics from receipt records."""
    total_spent = 0.0
    wasted_spent = 0.0
    usable_count = 0
    unusable_count = 0
    by_provider: dict[str, dict[str, Any]] = {}

    for rec in records:
        cost = float(rec.get("cost_usd") or 0.0)
        usable = bool(rec.get("usable"))
        mid = str(rec.get("miner_id") or "unknown")
        mname = rec.get("miner_name") or mid
        lat = rec.get("duration_ms")

        total_spent += cost
        if usable:
            usable_count += 1
        else:
            unusable_count += 1
            wasted_spent += cost

        entry = by_provider.setdefault(mid, {
            "miner_id": mid,
            "miner_name": mname,
            "asks": 0,
            "usable": 0,
            "unusable": 0,
            "spent_usd": 0.0,
            "latencies_ms": [],
        })
        entry["asks"] += 1
        entry["usable" if usable else "unusable"] += 1
        entry["spent_usd"] += cost
        if isinstance(lat, (int, float)):
            entry["latencies_ms"].append(float(lat))

    providers = []
    for entry in by_provider.values():
        lats = entry.pop("latencies_ms")
        spent = round(entry["spent_usd"], 6)
        entry["spent_usd"] = spent
        entry["median_latency_ms"] = round(statistics.median(lats)) if lats else None
        entry["cost_per_usable_usd"] = round(spent / entry["usable"], 6) if entry["usable"] else None
        providers.append(entry)

    providers.sort(key=lambda p: (-p["usable"], p["spent_usd"]))

    return {
        "total_asks": len(records),
        "usable_asks": usable_count,
        "unusable_asks": unusable_count,
        "total_spent_usd": round(total_spent, 6),
        "wasted_spent_usd": round(wasted_spent, 6),
        "providers": providers,
    }


def render_report(summary: dict[str, Any], escrow: dict[str, Any] | None = None) -> str:
    """Format escrow and receipt summary as Markdown."""
    lines = ["# Telegraph Escrow & Receipt Ledger Summary", ""]
    if escrow:
        lines.extend([
            "## Escrow Account",
            f"- **Address:** `{escrow.get('address', '-')}`",
            f"- **Raw ledger:** `{json.dumps(escrow, sort_keys=True)}`",
            "",
        ])
    lines.extend([
        "## Receipt Analytics",
        f"- **Total paid asks:** {summary['total_asks']}",
        f"- **Usable:** {summary['usable_asks']} | **Unusable:** {summary['unusable_asks']}",
        f"- **Total spent:** ${summary['total_spent_usd']:.4f} | **Wasted on unusable:** ${summary['wasted_spent_usd']:.4f}",
        "",
        "| Provider | Name | Asks | Usable | Unusable | Spent (USD) | Cost / Usable | Median Latency |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for p in summary["providers"]:
        cpu = f"${p['cost_per_usable_usd']:.4f}" if p["cost_per_usable_usd"] is not None else "n/a"
        lat = f"{p['median_latency_ms']} ms" if p["median_latency_ms"] is not None else "-"
        lines.append(
            f"| `{p['miner_id']}` | {p['miner_name']} | {p['asks']} | {p['usable']} | "
            f"{p['unusable']} | ${p['spent_usd']:.4f} | {cpu} | {lat} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Inspect Telegraph escrow balance and receipt JSONL logs")
    ap.add_argument("--receipts", nargs="*", default=[], help="Receipt JSONL file(s) or glob patterns")
    ap.add_argument("--address", default=None, help="EVM address (defaults to TELEGRAPH_AGENT_KEY if set)")
    ap.add_argument("--node", default=os.environ.get("TELEGRAPH_NODE", DEFAULT_NODE))
    ap.add_argument("--json", action="store_true", help="Output raw JSON instead of Markdown")
    args = ap.parse_args()

    addr = args.address
    if not addr and os.environ.get("TELEGRAPH_AGENT_KEY"):
        addr = Account.from_key(os.environ["TELEGRAPH_AGENT_KEY"]).address

    escrow = None
    if addr:
        try:
            escrow = fetch_escrow_account(addr, node=args.node)
            escrow.setdefault("address", addr)
        except Exception as exc:
            escrow = {"address": addr, "error": str(exc)}

    records = load_receipts(args.receipts)
    summary = summarize_receipts(records)

    if args.json:
        print(json.dumps({"escrow": escrow, "summary": summary}, indent=2))
    else:
        print(render_report(summary, escrow=escrow))


if __name__ == "__main__":
    main()
