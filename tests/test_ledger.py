"""Unit tests for the Telegraph escrow & receipt ledger analytics CLI."""
from __future__ import annotations

import json
from pathlib import Path

from nat_telegraph.ledger import load_receipts, render_report, summarize_receipts


def test_summarize_receipts_computes_usable_wasted_and_latency(tmp_path: Path):
    f = tmp_path / "receipts.jsonl"
    rows = [
        {"miner_id": "6255", "miner_name": "PREFLIGHT", "usable": True, "cost_usd": 0.01, "duration_ms": 400},
        {"miner_id": "6255", "miner_name": "PREFLIGHT", "usable": True, "cost_usd": 0.01, "duration_ms": 600},
        {"miner_id": "6274", "miner_name": "General Model", "usable": False, "cost_usd": 0.01, "duration_ms": 1200},
    ]
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    loaded = load_receipts([str(f)])
    assert len(loaded) == 3

    summary = summarize_receipts(loaded)
    assert summary["total_asks"] == 3
    assert summary["usable_asks"] == 2
    assert summary["unusable_asks"] == 1
    assert summary["total_spent_usd"] == 0.03
    assert summary["wasted_spent_usd"] == 0.01

    p6255 = next(p for p in summary["providers"] if p["miner_id"] == "6255")
    assert p6255["median_latency_ms"] == 500
    assert p6255["cost_per_usable_usd"] == 0.01

    p6274 = next(p for p in summary["providers"] if p["miner_id"] == "6274")
    assert p6274["cost_per_usable_usd"] is None

    md = render_report(summary, escrow={"address": "0x123", "available": 4900000})
    assert "PREFLIGHT" in md
    assert "$0.0100" in md
