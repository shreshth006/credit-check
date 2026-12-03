"""Unit tests for the Telegraph active provider discovery CLI."""
from __future__ import annotations

from nat_telegraph.providers import filter_miners, format_table, is_active_miner


def test_filter_miners_excludes_retired_and_matches_intent():
    miners = [
        {"id": 6255, "name": "PREFLIGHT", "slug": "a1-preflight", "activation_status": "active",
         "supported_intents": ["SSL_VERIFICATION_CERT", "DNS_RECORD_LOOKUP"], "min_price_usdc": 0.01},
        {"id": 20260828, "name": "PREFLIGHT (old)", "slug": "a1-old", "activation_status": "retired",
         "supported_intents": ["SSL_VERIFICATION_CERT"]},
        {"id": 5384, "name": "NetWire SSL", "slug": "netwire-ssl", "activation_status": "active",
         "supported_intents": ["SSL_VERIFICATION_CERT"]},
    ]

    assert is_active_miner(miners[0]) is True
    assert is_active_miner(miners[1]) is False

    ssl_active = filter_miners(miners, intent="SSL_VERIFICATION_CERT")
    assert [m["id"] for m in ssl_active] == [6255, 5384]

    by_kw = filter_miners(miners, search="netwire")
    assert [m["id"] for m in by_kw] == [5384]

    table = format_table(ssl_active)
    assert "`6255`" in table
    assert "NetWire SSL" in table
