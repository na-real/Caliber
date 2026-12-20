-- Refund Rate & Net Retained GMV by Campaign and Variant

SELECT
    pt.campaign_id,
    c.short_name,
    ea.variant,
    SUM(CASE WHEN pt.transaction_status IN ('succeeded', 'refunded') THEN 1 ELSE 0 END) AS gross_completed_txns,
    SUM(CASE WHEN pt.transaction_status = 'refunded' THEN 1 ELSE 0 END) AS refunded_txns,
    ROUND(
        100.0 * SUM(CASE WHEN pt.transaction_status = 'refunded' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN pt.transaction_status IN ('succeeded', 'refunded') THEN 1 ELSE 0 END), 0),
        2
    ) AS refund_rate_pct,
    ROUND(SUM(CASE WHEN pt.transaction_status = 'refunded' THEN pt.amount_usd ELSE 0 END), 2) AS refunded_gmv_usd,
    ROUND(SUM(CASE WHEN pt.transaction_status = 'succeeded' THEN pt.amount_usd ELSE 0 END), 2) AS net_retained_gmv_usd
FROM payment_transactions pt
JOIN experiment_assignments ea ON ea.assignment_id = pt.assignment_id
JOIN campaigns c ON c.campaign_id = pt.campaign_id
GROUP BY pt.campaign_id, c.short_name, ea.variant
ORDER BY pt.campaign_id, ea.variant;
