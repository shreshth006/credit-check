"""A paid Telegraph ask from Python, with the controls an agent needs before it spends.

Payment uses the node's escrow scheme: the wallet deposits test USDC once, and each ask
carries an EIP-191 signature over the challenge's message template. The signature proves
the wallet asked; it cannot move funds, and an ask that fails is not billed. This mirrors
the TypeScript buyer in src/desk/escrow.ts.

Controls:
  * max_per_call_usd   refuse a challenge priced above this
  * budget_usd         refuse once the session has spent this much
  * receipts_path      every paid answer is appended here as one JSON line
  * evidence check     an answer with found:false, an error, or no fields is marked
                       unusable, so the agent can rebuy elsewhere or say it does not know
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

DEFAULT_NODE = "https://devnode.telegraphprotocol.com"
SEPOLIA = "eip155:11155111"


class SpendRefused(Exception):
    """The ask was not sent because it would break a spending limit."""


def _micro_usdc(req: dict[str, Any]) -> int | None:
    amount = req.get("amount")
    if isinstance(amount, str) and amount.isdigit():
        return int(amount)
    try:
        usd = float(str(req.get("price", "")).replace("$", "").replace(",", ""))
    except ValueError:
        return None
    return round(usd * 1e6) if usd > 0 else None


def _requirements(res: httpx.Response) -> list[dict[str, Any]]:
    header = res.headers.get("payment-required")
    if header:
        try:
            accepts = json.loads(base64.b64decode(header)).get("accepts")
            if isinstance(accepts, list):
                return accepts
        except ValueError:
            pass
    try:
        accepts = res.json().get("accepts")
    except ValueError:
        return []
    return accepts if isinstance(accepts, list) else []


def escrow_header(private_key: str, req: dict[str, Any], now: int | None = None) -> str:
    """The X-PAYMENT header for one escrow-paid ask."""
    acct = Account.from_key(private_key)
    template = (req.get("extra") or {}).get("message")
    value = _micro_usdc(req)
    if not template or not value:
        raise ValueError("the escrow challenge has no message or amount to sign")
    now = int(time.time()) if now is None else now
    auth = {
        "from": acct.address,
        "to": req["payTo"],
        "value": str(value),
        "validAfter": str(now - 10),
        "validBefore": str(now + 60),  # the node allows at most a two-minute window
        "nonce": "0x" + secrets.token_hex(32),
    }
    message = (
        template.replace("{from}", auth["from"].lower())
        .replace("{nonce}", auth["nonce"])
        .replace("{validAfter}", auth["validAfter"])
        .replace("{validBefore}", auth["validBefore"])
    )
    sig = acct.sign_message(encode_defunct(text=message)).signature.hex()
    envelope = {
        "x402Version": 2,
        "scheme": "escrow",
        "network": req["network"],
        "payload": {"signature": sig if sig.startswith("0x") else "0x" + sig, "authorization": auth},
    }
    return base64.b64encode(json.dumps(envelope).encode()).decode()


def evidence_problem(answer: dict[str, Any]) -> str | None:
    """Why a paid answer should not be acted on, or None when it is usable."""
    if not answer.get("ok"):
        return answer.get("error") or "the ask failed"
    result = answer.get("result")
    if not isinstance(result, dict) or not result:
        return "the answer carried no fields"
    if result.get("found") is False:
        return "the provider reported it found nothing"
    if result.get("error"):
        return f"the provider returned an error: {result['error']}"
    empty = [k for k, v in result.items() if v is None or v == "" or v == []]
    if len(empty) * 2 > len(result):
        return f"most fields are empty ({', '.join(sorted(empty))})"
    return None


@dataclass
class TelegraphClient:
    private_key: str
    node: str = DEFAULT_NODE
    network: str = SEPOLIA
    max_per_call_usd: float = 0.05
    budget_usd: float = 1.0
    receipts_path: str | None = None
    timeout_s: float = 90.0
    related_miners: tuple[str, ...] = ()
    spent_usd: float = field(default=0.0, init=False)
    unusable_miners: dict[tuple[str, str], str] = field(default_factory=dict, init=False)

    @classmethod
    def from_env(cls, **kw: Any) -> "TelegraphClient":
        key = os.environ.get("TELEGRAPH_AGENT_KEY")
        if not key:
            raise RuntimeError("set TELEGRAPH_AGENT_KEY to the agent wallet's private key")
        kw.setdefault("node", os.environ.get("TELEGRAPH_NODE", DEFAULT_NODE))
        return cls(private_key=key, **kw)

    def ask(self, intent: str, query: str | None = None, params: dict[str, Any] | None = None,
            miner_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"intent": intent}
        if query:
            body["query"] = query
        if params:
            body["params"] = params
        url = f"{self.node}/engine/v1/ask" + (f"/{miner_id}" if miner_id else "")
        started = time.time()
        with httpx.Client(timeout=self.timeout_s) as http:
            first = http.post(url, json=body)
            res = first
            price_usd = 0.0
            if first.status_code == 402:
                req = next((r for r in _requirements(first)
                            if r.get("scheme") == "escrow" and r.get("network") == self.network), None)
                if req is None:
                    raise SpendRefused("the node offered no escrow payment on this network")
                micro = _micro_usdc(req) or 0
                price_usd = micro / 1e6
                if price_usd > self.max_per_call_usd:
                    raise SpendRefused(f"price ${price_usd:.4f} is above the per-call cap ${self.max_per_call_usd:.4f}")
                if self.spent_usd + price_usd > self.budget_usd:
                    raise SpendRefused(f"budget ${self.budget_usd:.2f} would be exceeded (spent ${self.spent_usd:.4f})")
                res = http.post(url, json=body, headers={"X-PAYMENT": escrow_header(self.private_key, req)})
        try:
            data = res.json()
        except ValueError:
            data = {}
        rh = res.headers.get("x-telegraph-receipt") or res.headers.get("x-payment-response")
        receipt = json.loads(base64.b64decode(rh)) if rh else None
        if res.is_success and receipt:
            self.spent_usd += price_usd
        answer = {
            "intent": intent,
            "request": body,
            "ok": res.is_success,
            "status": res.status_code,
            "miner_id": data.get("miner_id"),
            "miner_name": data.get("miner_name"),
            "result": data.get("result"),
            "cost_usd": data.get("cost_usd", price_usd if receipt else None),
            "signal_hash": data.get("signal_hash"),
            "receipt": receipt,
            "duration_ms": round((time.time() - started) * 1000),
            "error": None if res.is_success else (data.get("error") or data.get("message") or f"HTTP {res.status_code}"),
        }
        answer["related_party"] = answer["miner_id"] in self.related_miners
        answer["usable"] = evidence_problem(answer) is None
        answer["problem"] = evidence_problem(answer)
        if self.receipts_path and receipt:
            with open(self.receipts_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(answer, sort_keys=True) + "\n")
        return answer

    def ask_reliable(
        self,
        intent: str,
        query: str | None = None,
        params: dict[str, Any] | None = None,
        fallback_miners: tuple[str, ...] | list[str] = (),
    ) -> dict[str, Any]:
        """Ask the router first; if the answer is unusable, rebuy from fallback_miners.

        Tracks (intent, miner_id) pairs that returned unusable answers in this session
        so subsequent calls skip known-unusable fallback providers.
        """
        primary = self.ask(intent, query=query, params=params)
        if primary.get("usable"):
            return primary

        primary_id = str(primary.get("miner_id") or "")
        if primary_id:
            self.unusable_miners[(intent, primary_id)] = str(primary.get("problem") or "unusable")

        attempts = [primary]
        for candidate in fallback_miners:
            cid = str(candidate).strip()
            if not cid or cid == primary_id or (intent, cid) in self.unusable_miners:
                continue
            ans = self.ask(intent, query=query, params=params, miner_id=cid)
            attempts.append(ans)
            if ans.get("usable"):
                ans["rebought_from"] = {
                    "miner_id": primary_id or None,
                    "problem": primary.get("problem"),
                    "receipt_hash": (primary.get("receipt") or {}).get("receipt_hash"),
                }
                return ans
            self.unusable_miners[(intent, cid)] = str(ans.get("problem") or "unusable")

        return attempts[-1]
