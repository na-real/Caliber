-- Control vs. Treatment experiment summary + rank by net revenue lift
WITH arm_metrics AS (
    SELECT
        ea.campaign_id,
        c.short_name,
        ea.variant,
        COUNT(*)                                          AS n_assigned,
        SUM(ea.exposed)                                   AS n_exposed,
        SUM(ce.viewed)                                    AS n_viewed,
        SUM(ce.clicked)                                   AS n_clicked,
        SUM(ce.converted)                                 AS n_converted,
        SUM(ce.retained_30d)                              AS n_retained,
        SUM(ce.order_value_usd)                           AS gmv_usd,
        SUM(ce.net_revenue_usd)                           AS net_rev_usd,
        SUM(ce.discount_usd)                              AS discount_usd
    FROM experiment_assignments ea
    JOIN campaigns c         ON c.campaign_id = ea.campaign_id
    JOIN conversion_events ce ON ce.assignment_id = ea.assignment_id
    GROUP BY ea.campaign_id, c.short_name, ea.variant
)
SELECT
    campaign_id,
    short_name,
    variant,
    n_assigned,
    n_exposed,
    n_clicked,
    n_converted,
    ROUND(n_clicked * 100.0 / NULLIF(n_viewed, 0), 2)       AS ctr_pct,
    ROUND(n_converted * 100.0 / NULLIF(n_exposed, 0), 3)    AS cvr_pct,
    ROUND(n_retained * 100.0 / NULLIF(n_converted, 0), 1)   AS retention_30d_pct,
    ROUND(gmv_usd / NULLIF(n_converted, 0), 2)              AS aov_usd,
    ROUND(net_rev_usd / NULLIF(n_exposed, 0), 3)            AS net_arpu_usd,
    ROUND(net_rev_usd, 2)                                   AS total_net_rev_usd,
    ROUND(discount_usd, 2)                                  AS total_discount_usd,
    ROUND(n_assigned * 100.0 /
          SUM(n_assigned) OVER (PARTITION BY campaign_id), 2) AS traffic_share_pct
FROM arm_metrics
ORDER BY campaign_id, variant;
