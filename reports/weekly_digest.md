# PayPulse — Automated Weekly Executive Digest

**Generated:** 2026-12-20 19:36 UTC  
**Reporting Window:** 2026-02-01 to 2026-02-28 (28 days)  
**Engine:** SQLite 3 / PostgreSQL DDL + Python 3.13 (pandas, numpy, scipy, Flask)

---

## 1. Portfolio Snapshot

| Metric | Value |
| :--- | ---: |
| Exposed Experiment Users | 77,766 |
| Blended Conversion Rate | 8.64% |
| Net Marketing Revenue | $90,791.96 |
| Blended ROAS | 0.63x |
| Ship Winners | 2 / 5 |
| SRM Quality Alerts | 1 |
| Projected Annual Lift (SHIP) | $52,600.00 |
| Payment Attempts | 12,009 |
| Payment Success Rate | 54.15% |
| Succeeded GMV | $597,145.49 |
| Retry Recovery Rate | 36.94% |
| Recovered GMV via Retries | $60,571.52 |

## 2. A/B Experiment Scoreboard

| Campaign | Channel | Decision | Ctrl CVR | Treat CVR | Rel Lift | p-value | FDR q | SRM |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **CMP-01** Checkout Cashback | Checkout | `SHIP` | 9.94% | 11.99% | +20.71% | 1e-06 | 3e-06 | OK |
| **CMP-02** Pay Later Email | Email | `SHIP` | 5.97% | 7.08% | +18.62% | 0.002152 | 0.003587 | OK |
| **CMP-03** Push Re-engage | Mobile Push | `HOLD` | 5.19% | 6.06% | +16.94% | 0.0149 | 0.01862 | FLAG |
| **CMP-04** Merchant Referral | Referral | `EXTEND` | 5.19% | 5.88% | +13.41% | 0.2746 | 0.2746 | OK |
| **CMP-05** Rewards Onboarding | Onboarding | `KILL` | 13.22% | 11.01% | -16.70% | 4.4e-05 | 0.000111 | OK |

## 3. Payment Method Reliability

| Payment Method | Attempts | Success % | Failure % | Refund % | Succeeded GMV | Avg Ticket |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| PayPal Wallet | 4,809 | 54.29% | 43.69% | 3.58% | $236,693.60 | $90.65 |
| Card | 3,551 | 53.68% | 44.33% | 3.59% | $173,264.45 | $90.90 |
| Pay Later | 2,062 | 55.19% | 43.45% | 2.40% | $112,578.44 | $98.93 |
| Bank Transfer | 1,587 | 53.43% | 45.37% | 2.19% | $74,609.00 | $87.98 |

## 4. Top Payment Failure Reasons

| Reason | Status | Failures | Share | GMV at Risk |
| :--- | :--- | ---: | ---: | ---: |
| Insufficient Funds | `failed` | 1,783 | 33.70% | $146,751.73 |
| Risk Hold | `declined` | 1,254 | 23.70% | $103,521.79 |
| Issuer Declined | `declined` | 1,049 | 19.83% | $86,439.00 |
| Network Timeout | `failed` | 801 | 15.14% | $65,689.77 |
| Card Expired | `declined` | 211 | 3.99% | $16,700.78 |

## 5. Customer RFM Snapshot

| Segment | Customers | Share | Avg Txns | Avg GMV | Total GMV |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Needs Reactivation | 2,324 | 37.9% | 1.02 | $79.78 | $185,404.46 |
| Champions | 826 | 13.5% | 1.19 | $142.57 | $117,760.58 |
| Loyal High-Value | 780 | 12.7% | 1.15 | $141.15 | $110,099.39 |
| At Risk (High Value) | 745 | 12.1% | 1.06 | $134.23 | $99,999.71 |
| Promising | 1,462 | 23.8% | 1.01 | $57.37 | $83,881.35 |

## 6. Recommended Actions

- **`SHIP` CMP-01 (Checkout Cashback)**: Ship globally at 100%; clear statistically significant checkout lift
- **`SHIP` CMP-02 (Pay Later Email)**: Roll out Pay-in-4 reminder flow; strong AOV expansion drives revenue
- **`HOLD` CMP-03 (Push Re-engage)**: Sample Ratio Mismatch detected — freeze rollout & audit randomization
- **`EXTEND` CMP-04 (Merchant Referral)**: Inconclusive & underpowered — collect more sample before deciding
- **`KILL` CMP-05 (Rewards Onboarding)**: Rollback immediately; onboarding friction reduces activation
