-- Simpson's Paradox Diagnostic Audit by Campaign × Customer Tier
-- Compares within-tier conversion rates and treatment mix share.

SELECT
    ea.campaign_id,
    cu.customer_tier,
    SUM(CASE WHEN ea.variant = 'control' THEN 1 ELSE 0 END) AS ctrl_n,
    SUM(CASE WHEN ea.variant = 'treatment' THEN 1 ELSE 0 END) AS treat_n,
    ROUND(100.0 * SUM(CASE WHEN ea.variant = 'treatment' THEN 1 ELSE 0 END) / COUNT(*), 2) AS treat_share_pct,
    ROUND(100.0 * SUM(CASE WHEN ea.variant = 'control' THEN ce.converted ELSE 0 END) / NULLIF(SUM(CASE WHEN ea.variant = 'control' THEN 1 ELSE 0 END), 0), 2) AS ctrl_cvr_pct,
    ROUND(100.0 * SUM(CASE WHEN ea.variant = 'treatment' THEN ce.converted ELSE 0 END) / NULLIF(SUM(CASE WHEN ea.variant = 'treatment' THEN 1 ELSE 0 END), 0), 2) AS treat_cvr_pct,
    ROUND(
        100.0 * SUM(CASE WHEN ea.variant = 'treatment' THEN ce.converted ELSE 0 END) / NULLIF(SUM(CASE WHEN ea.variant = 'treatment' THEN 1 ELSE 0 END), 0)
        - 100.0 * SUM(CASE WHEN ea.variant = 'control' THEN ce.converted ELSE 0 END) / NULLIF(SUM(CASE WHEN ea.variant = 'control' THEN 1 ELSE 0 END), 0),
        2
    ) AS abs_diff_pp
FROM experiment_assignments ea
JOIN customers cu ON cu.customer_id = ea.customer_id
JOIN conversion_events ce ON ce.assignment_id = ea.assignment_id
WHERE ea.exposed = 1
GROUP BY ea.campaign_id, cu.customer_tier
ORDER BY ea.campaign_id, cu.customer_tier;
