"""Unit tests for the retailer service-assurance agent."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from unittest.mock import MagicMock

from nat_telegraph.retail_assurance import (
    assess_endpoint,
    cert_days_remaining,
    render_markdown,
    run_cycles,
)


def _mock_answer(
    miner_id: str,
    result: dict | None,
    usable: bool = True,
    receipt_hash: str = "0xabc123",
    cost_usd: float = 0.01,
) -> dict:
    return {
        "ok": True,
        "miner_id": miner_id,
        "miner_name": f"Miner {miner_id}",
        "related_party": miner_id == "20260828",
        "usable": usable,
        "problem": None if usable else "unusable",
        "result": result,
        "receipt": {"receipt_hash": receipt_hash},
        "cost_usd": cost_usd,
        "duration_ms": 250,
    }


def test_cert_days_remaining_from_int_and_iso():
    now = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    assert cert_days_remaining({"days_remaining": 14}) == 14
    assert cert_days_remaining({"valid_to": "2026-12-20T00:00:00Z"}, now=now) == 19
    assert cert_days_remaining({"not_after": "2026-11-20T00:00:00Z"}, now=now) == -11
    assert cert_days_remaining(None) is None


def test_confirmed_failure_writes_incident():
    client = MagicMock()
    client.spent_usd = 0.05
    # 4 primary checks: uptime healthy, api_health healthy, tls EXPIRED (down), dns healthy
    # + 1 second opinion for tls confirming failure
    client.ask.side_effect = [
        _mock_answer("101", {"up": True}, receipt_hash="0x01"),
        _mock_answer("101", {"healthy": True}, receipt_hash="0x02"),
        _mock_answer("101", {"certificate_valid": False, "days_remaining": -5}, receipt_hash="0x03"),
        _mock_answer("20260828", {"certificate_valid": False, "days_remaining": -5}, receipt_hash="0x04"),
        _mock_answer("101", {"has_record": True}, receipt_hash="0x05"),
    ]

    ep = {
        "retailer": "Walmart",
        "domain": "expired.badssl.com",
        "url": "https://expired.badssl.com",
        "health_url": "https://expired.badssl.com",
    }
    res = assess_endpoint(client, ep, fallback_miners=["20260828"], pause_s=0)
    assert len(res["incidents"]) == 1
    assert res["incidents"][0]["type"] == "confirmed_failure"
    assert res["incidents"][0]["primary_receipt"] == "0x03"
    assert res["incidents"][0]["second_receipt"] == "0x04"
    assert len(res["false_alarms"]) == 0


def test_false_alarm_caught_by_second_opinion_writes_no_incident():
    client = MagicMock()
    client.spent_usd = 0.05
    # Primary uptime says down=True, second opinion says up=True -> false alarm!
    client.ask.side_effect = [
        _mock_answer("999", {"up": False}, receipt_hash="0x11"),
        _mock_answer("20260828", {"up": True}, receipt_hash="0x12"),
        _mock_answer("101", {"healthy": True}, receipt_hash="0x13"),
        _mock_answer("101", {"certificate_valid": True, "days_remaining": 120}, receipt_hash="0x14"),
        _mock_answer("101", {"has_record": True}, receipt_hash="0x15"),
    ]

    ep = {
        "retailer": "CVS",
        "domain": "www.cvs.com",
        "url": "https://www.cvs.com",
        "health_url": "https://www.cvs.com/robots.txt",
    }
    res = assess_endpoint(client, ep, fallback_miners=["20260828"], pause_s=0)
    assert len(res["incidents"]) == 0
    assert len(res["false_alarms"]) == 1
    assert res["false_alarms"][0]["check"] == "uptime"
    assert res["false_alarms"][0]["second_receipt"] == "0x12"


def test_predictive_30_day_cert_expiry_flagged(tmp_path: Path):
    client = MagicMock()
    client.spent_usd = 0.05
    client.ask.side_effect = [
        _mock_answer("101", {"up": True}, receipt_hash="0x21"),
        _mock_answer("101", {"healthy": True}, receipt_hash="0x22"),
        _mock_answer("101", {"certificate_valid": True, "days_remaining": 18}, receipt_hash="0x23"),
        _mock_answer("20260828", {"certificate_valid": True, "days_remaining": 18}, receipt_hash="0x24"),
        _mock_answer("101", {"has_record": True}, receipt_hash="0x25"),
    ]

    inc_file = tmp_path / "incidents.jsonl"
    ep = {
        "retailer": "Walmart",
        "domain": "www.walmart.com",
        "url": "https://www.walmart.com",
        "health_url": "https://www.walmart.com/robots.txt",
    }
    report = run_cycles(
        client,
        endpoints=[ep],
        fallback_miners=["20260828"],
        cycles=1,
        incidents_path=str(inc_file),
        cycle_delay_s=0,
    )
    assert len(report["expiring_certificates"]) == 1
    assert report["expiring_certificates"][0]["days_remaining"] == 18
    assert inc_file.exists()
    logged = json.loads(inc_file.read_text().strip())
    assert logged["type"] == "tls_expiring_soon"
    md = render_markdown(report)
    assert "expiring_soon" in md
