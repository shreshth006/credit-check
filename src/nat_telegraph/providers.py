"""Discover active Telegraph providers by intent or keyword.

Queries /api/miners on the Telegraph node, filters out retired or inactive
registrations, and prints matching miner IDs so agents can pick reliable
primary/second-opinion providers without wasting escrow on retired IDs.

Usage:
  python -m nat_telegraph.providers --intent SSL_VERIFICATION_CERT
  python -m nat_telegraph.providers --search preflight
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Any

import httpx

from .client import DEFAULT_NODE

RETIRED_STATUSES = {"retired", "inactive", "suspended", "disabled"}


def fetch_miners(node: str = DEFAULT_NODE, limit: int = 200) -> list[dict[str, Any]]:
    """Fetch registered miners from the Telegraph node."""
    url = f"{node.rstrip('/')}/api/miners"
    res = httpx.get(url, params={"limit": limit}, timeout=20)
    res.raise_for_status()
    data = res.json()
    if isinstance(data, list):
        return data
    return data.get("miners") or data.get("data") or []


def is_active_miner(miner: dict[str, Any]) -> bool:
    """Return True unless the miner is explicitly marked retired/inactive."""
    status = str(miner.get("activation_status") or miner.get("status") or "").strip().lower()
    if status in RETIRED_STATUSES:
        return False
    if miner.get("retired") is True:
        return False
    return True


def filter_miners(
    miners: list[dict[str, Any]],
    intent: str | None = None,
    search: str | None = None,
    include_retired: bool = False,
) -> list[dict[str, Any]]:
    """Filter miners by active status, intent support, and/or keyword."""
    out: list[dict[str, Any]] = []
    intent_q = intent.strip().upper() if intent else None
    search_q = search.strip().lower() if search else None

    for m in miners:
        if not include_retired and not is_active_miner(m):
            continue
        supported = [str(i).upper() for i in (m.get("supported_intents") or m.get("intents") or [])]
        if intent_q and not any(intent_q in s for s in supported):
            continue
        if search_q:
            haystack = " ".join([
                str(m.get("id") or ""),
                str(m.get("name") or ""),
                str(m.get("slug") or ""),
                str(m.get("description") or ""),
                " ".join(supported),
            ]).lower()
            if search_q not in haystack:
                continue
        out.append(m)
    return out


def format_table(miners: list[dict[str, Any]]) -> str:
    """Render matching miners as a compact Markdown table."""
    lines = [
        "| ID | Name | Slug | Status | Min Price (USDC) |",
        "|---|---|---|---|---|",
    ]
    for m in miners:
        mid = m.get("id") or m.get("miner_id") or "-"
        name = str(m.get("name") or "-").replace("|", "/")
        slug = m.get("slug") or "-"
        status = m.get("activation_status") or m.get("status") or "active"
        price = m.get("min_price_usdc")
        if isinstance(price, (int, float)) or (isinstance(price, str) and price.isdigit()):
            val = float(price)
            price_str = f"${val / 1e6:.4f}" if val >= 100 else f"${val:.4f}"
        else:
            price_str = "-"
        lines.append(f"| `{mid}` | {name} | `{slug}` | {status} | {price_str} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="List active Telegraph providers by intent or keyword")
    ap.add_argument("--intent", default=None, help="Filter by supported intent (e.g. SSL_VERIFICATION_CERT)")
    ap.add_argument("--search", default=None, help="Filter by keyword in name, slug, or description")
    ap.add_argument("--include-retired", action="store_true", help="Include retired/inactive miners")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--node", default=os.environ.get("TELEGRAPH_NODE", DEFAULT_NODE))
    ap.add_argument("--json", action="store_true", help="Print JSON output")
    args = ap.parse_args()

    miners = fetch_miners(node=args.node, limit=args.limit)
    matched = filter_miners(
        miners,
        intent=args.intent,
        search=args.search,
        include_retired=args.include_retired,
    )
    if args.json:
        print(json.dumps(matched, indent=2))
    else:
        print(f"Found {len(matched)} provider(s):\n")
        print(format_table(matched))


if __name__ == "__main__":
    main()
