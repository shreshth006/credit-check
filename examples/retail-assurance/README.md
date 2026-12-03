# Retailer Public-Endpoint Service-Assurance Agent

Monitors public endpoints for retail estates (e.g. **Walmart** and **CVS**) using Telegraph Protocol's escrow-paid intelligence tools (`nat_telegraph.TelegraphClient`).

## What each cycle does

1. **Multi-signal external checks** per endpoint:
   - `SERVER_UPTIME_MONITOR` — external reachability
   - `API_HEALTH_CHECK` — HTTP 2xx health probe
   - `SSL_VERIFICATION_CERT` — live TLS handshake, chain trust, and expiry date
   - `DNS_RECORD_LOOKUP` — live `A` record resolution
2. **Evidence gate + rebuy:** If the router's top-ranked provider returns an unusable answer (e.g. free-text LLM refusal caught by `evidence_problem()`), the agent automatically rebuys once from a specialized fallback provider (`6255`, `5384`, `6204`).
3. **Second-opinion confirmation:** Whenever a primary provider reports a failure (`down: true`) or a certificate expiring within 30 days, the agent buys an independent second opinion from a different `miner_id`.
4. **Zero false-alarm incidents:** An incident is written to `*-incidents.jsonl` **only when both providers confirm the failure**. If the second provider reports healthy, the check is logged as `false_alarm_caught` and no incident is opened.
5. **Predictive reliability:** TLS certificates with `0 <= days_remaining <= 30` are flagged in `expiring_certificates` before an outage occurs.

## Setup (Sepolia Testnet)

1. Install `nat-telegraph`:
   ```sh
   pip install -e .
   ```
2. Fund a Sepolia wallet with a small amount of Sepolia ETH (for gas), mint test USDC on `0xcc194e1a843B658526D0D5C431f670028582Ae17`, and deposit into the **current Diamond** `0x72a70e949362670Bf8bceAd24eFC5b8f950aa08b` via `depositUSDC` (do **not** use the retired `0x3624...` contract). A helper is included:
   ```sh
   export TELEGRAPH_AGENT_KEY=0x...
   python scripts/fund_escrow.py --usdc 5.0
   ```
3. Run a cycle:
   ```sh
   python -m nat_telegraph.retail_assurance \
     --endpoints workloads/retail-endpoints.json \
     --out results/retail-assurance-live.json \
     --cycles 1
   ```

## Live Run Summary (2 Dec 2026, Ethereum Sepolia)

- **Escrow funding tx (Diamond `depositUSDC`):** `0x8e94812e9d2f7290299f953b48e36e7279d2cb4eb6ef0142f24249c967ba48c2`
- **Total spent:** `$0.1300` (Sepolia test USDC)
- **Full log & receipts:** [`results/retail-assurance-live.md`](../../results/retail-assurance-live.md), [`results/retail-assurance-live-receipts.jsonl`](../../results/retail-assurance-live-receipts.jsonl), [`results/retail-assurance-live-incidents.jsonl`](../../results/retail-assurance-live-incidents.jsonl)

Key observations from the live run:
- `www.walmart.com` & `www.cvs.com`: TLS verified healthy by `6278` (NetWire SSL Verification); DNS verified healthy by `6274`.
- `expired.badssl.com`: TLS **confirmed failure** by two independent providers (`6278` receipt `0xf568926bde...` and `6255` receipt `0xcef463ee0a...`) → 1 confirmed incident written.
- **False-alarm & unusable-evidence protection:** When `6274` (general model) returned free-text guesses (e.g. claiming Walmart's cert expires in 2024), `evidence_problem()` rejected them as `unusable` before any incident was opened. The `false_alarm_caught` second-opinion disagreement path is additionally covered by `tests/test_retail_assurance.py`.

## Limits

- **Intent schema availability:** On the Telegraph devnode, `SERVER_UPTIME_MONITOR` and `API_HEALTH_CHECK` currently return `no_compatible_miner` on specialized providers (`6255`) and free-text refusals on `6274`, so those checks are marked `unusable` rather than false outages.
- **Certificate expiry dates:** Some TLS providers only return `{"certificate_valid": true|false}` without `days_remaining` or `valid_to`, so the 30-day predictive check triggers only when a provider includes an expiry field.
- **Related-party disclosure:** Provider `6255` (PREFLIGHT) is labelled `related_party: true` when `--related 6255` is set.
- **Spend caps:** Protected by `max_per_call_usd` and `budget_usd`; a cycle stops cleanly with `SpendRefused` if the budget is exhausted.
