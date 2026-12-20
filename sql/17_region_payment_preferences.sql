-- Regional Payment Method Preferences & Average Ticket Size

WITH reg_method AS (
    SELECT
        cu.region,
        pt.payment_method,
        COUNT(*) AS txns,
        SUM(pt.amount_usd) AS gmv_usd
    FROM payment_transactions pt
    JOIN customers cu ON cu.customer_id = pt.customer_id
    WHERE pt.transaction_status = 'succeeded'
    GROUP BY cu.region, pt.payment_method
)
SELECT
    region,
    payment_method,
    txns,
    ROUND(100.0 * txns / SUM(txns) OVER (PARTITION BY region), 2) AS region_share_pct,
    ROUND(gmv_usd, 2) AS gmv_usd,
    ROUND(gmv_usd / NULLIF(txns, 0), 2) AS avg_ticket_usd
FROM reg_method
ORDER BY region, region_share_pct DESC;
