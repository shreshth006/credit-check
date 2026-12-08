# Credit Check

Decides whether a customer's service-credit claim against a network or cloud provider holds up, from the provider's own public incident record, with second opinions bought through [Telegraph](https://telegraphprotocol.com). Statseeker use case #44; Telegraph Hackathon Season II, Apps & Agents track.

This repository was split out of [nat-telegraph](https://github.com/shreshth006/nat-telegraph) on 8 Dec 2026 so the app has a home of its own. The commit history before that date is the shared history of that repository. The Telegraph client in `src/nat_telegraph/client.py` is the same one the nat-telegraph plugin uses.

## Install and test

```sh
pip install -e . pytest
PYTHONPATH=src python -m pytest tests
export TELEGRAPH_AGENT_KEY=0x...   # a Sepolia wallet with test USDC deposited in Telegraph escrow (scripts/fund_escrow.py)
```

**Walkthrough (0:40):** https://youtu.be/am8Mp25yEpA

`python -m nat_telegraph.sla_assure --claims sla/claims.json --contracts sla/contracts.json --out results/X.json`

Decides whether a customer's service-credit claim is valid. For each claim the agent:

1. reads the provider's **own public incident record** (Statuspage API, live);
2. applies the contract in code: covered components, which incident impacts count as downtime, the availability target and the credit tiers;
3. compares the result with the customer's monitoring;
4. buys second opinions from Telegraph's `SLA_COMPLIANCE_GENERAL` specialists.

The decision stays in code. A specialist that disagrees for the same month flags the claim for review. An opinion about a different period doesn't count.

**Run of 2 Dec 2026** (Sepolia, test USDC, 11 paid asks, $0.09). The incidents are real; the **contracts are sample terms, not the providers' actual SLAs**; the customer monitoring is simulated.

| Claim | Decision | Why |
|---|---|---|
| Cloudflare Magic Transit, 24 Nov | **VALID**, 50% ($4,000) | A real 1,247-minute major incident: 97.11% availability against a 99.99% target |
| Dashboard outage under the Magic Transit contract | **INVALID** | Dashboard isn't a covered component |
| Cloudflare R2 500 errors | **INVALID** | Every R2 incident in November was "minor" (degradation); the contract counts major and critical only |
| GitHub Git/API, claiming 25% | **PARTIAL**, 10% ($2,100) | 177 counted minutes, 99.59%: 10% owed, not 25% |
| GitHub API, customer probes saw 360 min | **VALID**, 10% | The provider's record counts 177 min; the gap is flagged for a look |
| DigitalOcean SFO3 errors | **INVALID** | One minor incident; nothing counted |

What the specialists said:
- **TxLens** reports GitHub API Requests at **99.924%** for November (met). Our sample contract counts every minute of a major or critical incident as full downtime (99.59%). Both GitHub claims are therefore marked **REVIEW** before paying out.
- **Statuspage SLA Auditor (7410311)** always answers for the last 90 days, not the claimed month, so its verdicts aren't counted. It also refused component names such as "Git Operations".
- **ChainSight (302)** returned empty fields every time.

Full table: `results/sla-assurance-2026-12-02.md`.

## Limits, stated plainly

- Testnet only (Ethereum Sepolia). Test USDC has no monetary value.
- The contracts are sample terms and the customer monitoring is simulated; the incidents are real.
