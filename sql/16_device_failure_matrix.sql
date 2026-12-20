-- Device × Payment Method Failure Rate Matrix
-- Identifies checkout friction hotspots across Mobile App, Mobile Web, and Desktop.

SELECT
    cu.device_type,
    pt.payment_method,
    COUNT(*) AS total_attempts,
    SUM(CASE WHEN pt.transaction_status = 'succeeded' THEN 1 ELSE 0 END) AS succeeded_txns,
    SUM(CASE WHEN pt.transaction_status IN ('failed', 'declined') THEN 1 ELSE 0 END) AS failed_txns,
    ROUND(100.0 * SUM(CASE WHEN pt.transaction_status IN ('failed', 'declined') THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct,
    ROUND(AVG(CASE WHEN pt.transaction_status = 'succeeded' THEN pt.amount_usd END), 2) AS avg_ticket_usd
FROM payment_transactions pt
JOIN customers cu ON cu.customer_id = pt.customer_id
GROUP BY cu.device_type, pt.payment_method
ORDER BY failure_rate_pct DESC;
