-- Segment interaction analysis: Region x Channel and Device x Tier lift
WITH seg_stats AS (
    SELECT
        ea.campaign_id,
        cu.region,
        cu.device_type,
        cu.customer_tier,
        SUM(CASE WHEN ea.variant = 'control' THEN ea.exposed ELSE 0 END)     AS ctrl_n,
        SUM(CASE WHEN ea.variant = 'control' THEN ce.converted ELSE 0 END)   AS ctrl_conv,
        SUM(CASE WHEN ea.variant = 'treatment' THEN ea.exposed ELSE 0 END)   AS treat_n,
        SUM(CASE WHEN ea.variant = 'treatment' THEN ce.converted ELSE 0 END) AS treat_conv,
        SUM(ce.net_revenue_usd)                                              AS net_revenue_usd
    FROM experiment_assignments ea
    JOIN customers cu         ON cu.customer_id = ea.customer_id
    JOIN conversion_events ce ON ce.assignment_id = ea.assignment_id
    GROUP BY ea.campaign_id, cu.region, cu.device_type, cu.customer_tier
)
SELECT
    region,
    device_type,
    SUM(ctrl_n)                                                     AS ctrl_exposed,
    SUM(treat_n)                                                    AS treat_exposed,
    ROUND(SUM(ctrl_conv)  * 100.0 / NULLIF(SUM(ctrl_n), 0), 2)      AS ctrl_cvr_pct,
    ROUND(SUM(treat_conv) * 100.0 / NULLIF(SUM(treat_n), 0), 2)     AS treat_cvr_pct,
    ROUND(
        (SUM(treat_conv) * 1.0 / NULLIF(SUM(treat_n), 0)
         - SUM(ctrl_conv) * 1.0 / NULLIF(SUM(ctrl_n), 0))
        / NULLIF(SUM(ctrl_conv) * 1.0 / NULLIF(SUM(ctrl_n), 0), 0) * 100.0,
        2
    )                                                               AS rel_lift_pct,
    ROUND(SUM(net_revenue_usd), 2)                                  AS total_net_rev_usd
FROM seg_stats
GROUP BY region, device_type
ORDER BY rel_lift_pct DESC;
