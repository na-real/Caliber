-- Acquisition Source Quality: Conversion, Retention & ARPU

SELECT
    cu.acquisition_src,
    COUNT(DISTINCT ea.customer_id) AS exposed_customers,
    SUM(ce.converted) AS conversions,
    ROUND(100.0 * SUM(ce.converted) / NULLIF(COUNT(ea.assignment_id), 0), 2) AS cvr_pct,
    ROUND(100.0 * SUM(ce.retained_30d) / NULLIF(SUM(ce.converted), 0), 2) AS retention_30d_pct,
    ROUND(SUM(ce.order_value_usd), 2) AS total_gmv_usd,
    ROUND(SUM(ce.net_revenue_usd), 2) AS total_net_rev_usd,
    ROUND(SUM(ce.net_revenue_usd) / NULLIF(COUNT(ea.assignment_id), 0), 2) AS net_arpu_usd
FROM experiment_assignments ea
JOIN customers cu ON cu.customer_id = ea.customer_id
JOIN conversion_events ce ON ce.assignment_id = ea.assignment_id
WHERE ea.exposed = 1
GROUP BY cu.acquisition_src
ORDER BY total_net_rev_usd DESC;
