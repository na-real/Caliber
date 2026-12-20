-- Weekly Campaign Pacing & Revenue Velocity (Weeks 1-4 of Feb 2026)
-- ANSI-portable date bucketing via SUBSTR() (no dialect-specific date funcs).

WITH bucketed AS (
    SELECT
        ce.campaign_id,
        CASE
            WHEN SUBSTR(ce.event_date, 9, 2) <= '07' THEN 'Week 1 (Feb 01-07)'
            WHEN SUBSTR(ce.event_date, 9, 2) <= '14' THEN 'Week 2 (Feb 08-14)'
            WHEN SUBSTR(ce.event_date, 9, 2) <= '21' THEN 'Week 3 (Feb 15-21)'
            ELSE 'Week 4 (Feb 22-28)'
        END AS campaign_week,
        ea.exposed,
        ce.converted,
        ce.order_value_usd,
        ce.net_revenue_usd
    FROM conversion_events ce
    JOIN experiment_assignments ea ON ea.assignment_id = ce.assignment_id
)
SELECT
    campaign_id,
    campaign_week,
    SUM(exposed) AS exposed_users,
    SUM(converted) AS conversions,
    ROUND(100.0 * SUM(converted) / NULLIF(SUM(exposed), 0), 2) AS cvr_pct,
    ROUND(SUM(order_value_usd), 2) AS gmv_usd,
    ROUND(SUM(net_revenue_usd), 2) AS net_rev_usd
FROM bucketed
GROUP BY campaign_id, campaign_week
ORDER BY campaign_id, campaign_week;
