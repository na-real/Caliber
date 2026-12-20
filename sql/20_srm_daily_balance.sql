-- Sample Ratio Mismatch (SRM) Daily Balance Audit
-- Pinpoints whether traffic imbalance is persistent across the full test window.

SELECT
    campaign_id,
    assigned_date,
    COUNT(*) AS total_assigned,
    SUM(CASE WHEN variant = 'control' THEN 1 ELSE 0 END) AS ctrl_assigned,
    SUM(CASE WHEN variant = 'treatment' THEN 1 ELSE 0 END) AS treat_assigned,
    ROUND(100.0 * SUM(CASE WHEN variant = 'treatment' THEN 1 ELSE 0 END) / COUNT(*), 2) AS treat_share_pct,
    ROUND(100.0 * SUM(CASE WHEN variant = 'treatment' THEN 1 ELSE 0 END) / COUNT(*) - 50.0, 2) AS drift_from_50_pp
FROM experiment_assignments
GROUP BY campaign_id, assigned_date
ORDER BY campaign_id, assigned_date;
