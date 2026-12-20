-- Retry Recovery Analysis by Payment Method
-- Measures how effectively retries recover initially failed/declined checkouts.

SELECT
    payment_method,
    SUM(CASE WHEN is_retry = 0 THEN 1 ELSE 0 END) AS initial_attempts,
    SUM(CASE WHEN is_retry = 1 THEN 1 ELSE 0 END) AS retry_attempts,
    SUM(CASE WHEN is_retry = 1 AND transaction_status IN ('succeeded', 'refunded') THEN 1 ELSE 0 END) AS retry_recovered_txns,
    ROUND(
        100.0 * SUM(CASE WHEN is_retry = 1 AND transaction_status IN ('succeeded', 'refunded') THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN is_retry = 1 THEN 1 ELSE 0 END), 0),
        2
    ) AS retry_recovery_rate_pct,
    ROUND(
        SUM(CASE WHEN is_retry = 1 AND transaction_status = 'succeeded' THEN amount_usd ELSE 0 END),
        2
    ) AS recovered_gmv_usd
FROM payment_transactions
GROUP BY payment_method
ORDER BY recovered_gmv_usd DESC;
