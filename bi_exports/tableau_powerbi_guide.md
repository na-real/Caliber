# Tableau & Power BI Dashboard Build Guide

The CSV files in `bi_exports/` are formatted as a **clean star schema** so you can connect Tableau Desktop, Tableau Public, or Power BI Desktop in under 5 minutes without additional wrangling.

## Data Model (Star Schema)

| Table | Role | Primary / Foreign Key | Granularity |
| :--- | :--- | :--- | :--- |
| `fact_experiments.csv` | Fact | `campaign_id`, `region`, `device_type`, `customer_tier` | 1 row per campaign × variant × segment |
| `fact_daily_trends.csv` | Fact | `campaign_id`, `date` | 1 row per campaign × day (28 days) |
| `summary_ab_results.csv` | Summary Fact | `campaign_id` | 1 row per experiment (pre-computed SciPy stats) |
| `dim_campaigns.csv` | Dimension | `campaign_id` | 1 row per campaign |
| `dim_segments.csv` | Dimension | `region`, `device_type`, `customer_tier` | 1 row per customer segment |

**Join Relationships:**
- `fact_experiments.campaign_id` → `dim_campaigns.campaign_id` (Many-to-One)
- `fact_daily_trends.campaign_id` → `dim_campaigns.campaign_id` (Many-to-One)
- `summary_ab_results.campaign_id` → `dim_campaigns.campaign_id` (One-to-One)

---

## Tableau Calculated Fields

```text
// Conversion Rate (CVR)
SUM([conversions]) / SUM([users_exposed])

// Click-Through Rate (CTR)
SUM([clicks]) / SUM([impressions])

// Control CVR (LOD)
{ FIXED [campaign_id] : SUM(IF [variant] = "control" THEN [conversions] END) }
/ { FIXED [campaign_id] : SUM(IF [variant] = "control" THEN [users_exposed] END) }

// Treatment CVR (LOD)
{ FIXED [campaign_id] : SUM(IF [variant] = "treatment" THEN [conversions] END) }
/ { FIXED [campaign_id] : SUM(IF [variant] = "treatment" THEN [users_exposed] END) }

// Relative Conversion Lift (%)
([Treatment CVR] - [Control CVR]) / [Control CVR]

// ROAS
SUM([net_revenue_usd]) / (MAX([budget_usd]) + SUM([discount_usd]))

// 30-Day Retention Rate
SUM([retained_30d]) / SUM([conversions])
```

## Power BI DAX Measures

```dax
CVR = DIVIDE(SUM(fact_experiments[conversions]), SUM(fact_experiments[users_exposed]), 0)

CTR = DIVIDE(SUM(fact_experiments[clicks]), SUM(fact_experiments[impressions]), 0)

Control CVR =
CALCULATE([CVR], fact_experiments[variant] = "control")

Treatment CVR =
CALCULATE([CVR], fact_experiments[variant] = "treatment")

Relative Lift % =
DIVIDE([Treatment CVR] - [Control CVR], [Control CVR], 0)

Net Revenue = SUM(fact_experiments[net_revenue_usd])

Blended ROAS =
DIVIDE(
    [Net Revenue],
    SUM(dim_campaigns[budget_usd]) + SUM(fact_experiments[discount_usd]),
    0
)
```

---

## Recommended 4-Panel Dashboard Layout

1. **Executive KPI Ribbon**: Total Exposed Users, Blended CVR, Total Net Revenue, Blended ROAS, SRM Alerts, Projected Annual Lift.
2. **Experiment Lift Forest Plot (`summary_ab_results.csv`)**: Plot `rel_lift_pct` as circles with Gantt error bars (`ci_rel_low_pct` to `ci_rel_high_pct`), vertical reference line at `0%`, colored by `decision` (`SHIP`, `HOLD`, `EXTEND`, `KILL`).
3. **Sequential Peeking Trend (`fact_daily_trends.csv`)**: Dual-line chart showing `ctrl_cum_cvr` vs. `treat_cum_cvr` and a bottom sparkline of `cum_p_value` with an `alpha = 0.05` reference band.
4. **Segment Lift Heatmap (`fact_experiments.csv`)**: Rows = `region`, Columns = `device_type` or `customer_tier`, Color = `Relative Lift %` (diverging red → slate → emerald). Filter by `campaign_id` to inspect **CMP-03 Simpson's Paradox**.
