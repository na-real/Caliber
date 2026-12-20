-- Top Payment Failure & Decline Reasons with Revenue at Risk
-- Compatible with SQLite 3 and PostgreSQL

WITH failures AS (
    SELECT
        payment_method,
        transaction_status,
        COALESCE(failure_reason, 'Unknown') AS failure_reason,
        amount_usd
    FROM payment_transactions
    WHERE transaction_status IN ('failed', 'declined')
)
SELECT
    failure_reason,
    transaction_status,
    COUNT(*) AS failure_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_failures_pct,
    ROUND(SUM(amount_usd), 2) AS attempted_gmv_at_risk_usd,
    ROUND(AVG(amount_usd), 2) AS avg_failed_amount_usd
FROM failures
GROUP BY failure_reason, transaction_status
ORDER BY failure_count DESC;
