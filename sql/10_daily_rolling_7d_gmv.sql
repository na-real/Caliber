-- Daily GMV, Succeeded Transactions & 7-Day Rolling Moving Average
-- Uses window frame ROWS BETWEEN 6 PRECEDING AND CURRENT ROW

WITH daily AS (
    SELECT
        transaction_date,
        COUNT(*) AS total_attempts,
        SUM(CASE WHEN transaction_status = 'succeeded' THEN 1 ELSE 0 END) AS succeeded_txns,
        ROUND(SUM(CASE WHEN transaction_status = 'succeeded' THEN amount_usd ELSE 0 END), 2) AS daily_gmv_usd,
        ROUND(100.0 * SUM(CASE WHEN transaction_status IN ('failed', 'declined') THEN 1 ELSE 0 END) / COUNT(*), 2) AS daily_failure_rate_pct
    FROM payment_transactions
    GROUP BY transaction_date
)
SELECT
    transaction_date,
    total_attempts,
    succeeded_txns,
    daily_gmv_usd,
    ROUND(AVG(daily_gmv_usd) OVER (ORDER BY transaction_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS rolling_7d_avg_gmv_usd,
    ROUND(SUM(daily_gmv_usd) OVER (ORDER BY transaction_date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS cumulative_gmv_usd,
    daily_failure_rate_pct
FROM daily
ORDER BY transaction_date;
