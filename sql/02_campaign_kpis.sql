-- Campaign-level business KPIs: reach, CTR, CVR, gross/net revenue, ROAS, CAC, and profit margin
WITH campaign_rollups AS (
    SELECT
        c.campaign_id,
        c.short_name,
        c.channel,
        c.budget_usd,
        COUNT(DISTINCT ea.customer_id)                                  AS users_assigned,
        SUM(ea.exposed)                                                 AS users_exposed,
        SUM(ce.viewed)                                                  AS impressions,
        SUM(ce.clicked)                                                 AS clicks,
        SUM(ce.converted)                                               AS conversions,
        SUM(ce.retained_30d)                                            AS retained_30d,
        ROUND(SUM(ce.order_value_usd), 2)                               AS gross_volume_usd,
        ROUND(SUM(ce.discount_usd), 2)                                  AS promo_cost_usd,
        ROUND(SUM(ce.net_revenue_usd), 2)                               AS net_revenue_usd,
        ROUND(SUM(CASE WHEN ea.variant = 'treatment' THEN ce.converted ELSE 0 END) * 1.0 /
              NULLIF(SUM(CASE WHEN ea.variant = 'treatment' THEN ea.exposed ELSE 0 END), 0), 5) AS treat_cvr,
        ROUND(SUM(CASE WHEN ea.variant = 'control' THEN ce.converted ELSE 0 END) * 1.0 /
              NULLIF(SUM(CASE WHEN ea.variant = 'control' THEN ea.exposed ELSE 0 END), 0), 5)   AS ctrl_cvr
    FROM campaigns c
    JOIN experiment_assignments ea ON ea.campaign_id = c.campaign_id
    JOIN conversion_events ce      ON ce.assignment_id = ea.assignment_id
    GROUP BY c.campaign_id, c.short_name, c.channel, c.budget_usd
)
SELECT
    campaign_id,
    short_name,
    channel,
    budget_usd,
    users_assigned,
    users_exposed,
    clicks,
    conversions,
    ROUND(clicks * 100.0 / NULLIF(impressions, 0), 2)                  AS ctr_pct,
    ROUND(conversions * 100.0 / NULLIF(users_exposed, 0), 2)           AS cvr_pct,
    ROUND((treat_cvr - ctrl_cvr) / NULLIF(ctrl_cvr, 0) * 100.0, 2)     AS observed_rel_lift_pct,
    gross_volume_usd,
    promo_cost_usd,
    net_revenue_usd,
    ROUND(net_revenue_usd / NULLIF(conversions, 0), 2)                 AS net_rev_per_conv_usd,
    ROUND((budget_usd + promo_cost_usd) / NULLIF(conversions, 0), 2)   AS blended_cpa_usd,
    ROUND(net_revenue_usd / NULLIF(budget_usd + promo_cost_usd, 0), 2) AS roas,
    ROUND((net_revenue_usd - (budget_usd + promo_cost_usd)) /
          NULLIF(budget_usd + promo_cost_usd, 0) * 100.0, 1)           AS net_roi_pct,
    ROUND(retained_30d * 100.0 / NULLIF(conversions, 0), 1)            AS retention_30d_pct
FROM campaign_rollups
ORDER BY roas DESC;
