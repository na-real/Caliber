-- Payment Method Reliability, Volume & Processing Fee Economics
-- Compatible with SQLite 3 and PostgreSQL

SELECT
    payment_method,
    COUNT(*) AS total_attempts,
    SUM(CASE WHEN transaction_status = 'succeeded' THEN 1 ELSE 0 END) AS succeeded_txns,
    SUM(CASE WHEN transaction_status = 'failed' THEN 1 ELSE 0 END) AS failed_txns,
    SUM(CASE WHEN transaction_status = 'declined' THEN 1 ELSE 0 END) AS declined_txns,
    SUM(CASE WHEN transaction_status = 'refunded' THEN 1 ELSE 0 END) AS refunded_txns,
    ROUND(100.0 * SUM(CASE WHEN transaction_status = 'succeeded' THEN 1 ELSE 0 END) / COUNT(*), 2) AS success_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN transaction_status IN ('failed', 'declined') THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN transaction_status = 'refunded' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN transaction_status IN ('succeeded', 'refunded') THEN 1 ELSE 0 END), 0), 2) AS refund_rate_pct,
    ROUND(SUM(CASE WHEN transaction_status = 'succeeded' THEN amount_usd ELSE 0 END), 2) AS succeeded_gmv_usd,
    ROUND(AVG(CASE WHEN transaction_status = 'succeeded' THEN amount_usd END), 2) AS avg_ticket_usd,
    ROUND(SUM(processing_fee_usd), 2) AS total_fees_usd
FROM payment_transactions
GROUP BY payment_method
ORDER BY succeeded_gmv_usd DESC;
