# Retailer Service-Assurance Run Report

- **Run at:** 2026-12-02T17:38:19.092799+00:00
- **Cycles:** 1
- **Total spent:** $0.1300 (Sepolia test USDC)
- **Confirmed incidents:** 1
- **False alarms caught by second opinion:** 0
- **Certificates expiring <= 30d:** 0

| Cycle | Retailer | Domain | Check | Verdict | Primary (Receipt) | Second Opinion (Receipt) |
|---|---|---|---|---|---|---|
| 1 | Walmart | `www.walmart.com` | uptime | **unusable** | 6255 (`-`) | - |
| 1 | Walmart | `www.walmart.com` | api_health | **unusable** | 6255 (`-`) | - |
| 1 | Walmart | `www.walmart.com` | tls | **healthy** | 6278 (`0x70d364c6f2`) | - |
| 1 | Walmart | `www.walmart.com` | dns | **healthy** | 6274 (`0x4480d6e0aa`) | - |
| 1 | CVS | `www.cvs.com` | uptime | **unusable** | 6255 (`-`) | - |
| 1 | CVS | `www.cvs.com` | api_health | **unusable** | 6255 (`-`) | - |
| 1 | CVS | `www.cvs.com` | tls | **healthy** | 6278 (`0x7399948326`) | - |
| 1 | CVS | `www.cvs.com` | dns | **healthy** | 6274 (`0xa82606f724`) | - |
| 1 | TLS Expiry Canary (BadSSL) | `expired.badssl.com` | uptime | **unusable** | 6255 (`-`) | - |
| 1 | TLS Expiry Canary (BadSSL) | `expired.badssl.com` | api_health | **unusable** | 6255 (`-`) | - |
| 1 | TLS Expiry Canary (BadSSL) | `expired.badssl.com` | tls | **confirmed_failure** | 6278 (`0xf568926bde`) | 6255 (`0xcef463ee0a`) |
| 1 | TLS Expiry Canary (BadSSL) | `expired.badssl.com` | dns | **unusable** | 6255 (`-`) | - |
