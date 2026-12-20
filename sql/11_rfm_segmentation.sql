-- Customer RFM Segmentation (Recency, Frequency, Monetary) using NTILE(4)
-- Produces actionable wallet segments for targeted lifecycle marketing.

WITH cust_txns AS (
    SELECT
        customer_id,
        MAX(transaction_date) AS last_txn_date,
        COUNT(*) AS frequency,
        SUM(amount_usd) AS monetary_usd
    FROM payment_transactions
    WHERE transaction_status = 'succeeded'
    GROUP BY customer_id
),
scored AS (
    SELECT
        customer_id,
        last_txn_date,
        frequency,
        monetary_usd,
        NTILE(4) OVER (ORDER BY last_txn_date ASC) AS r_score,
        NTILE(4) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(4) OVER (ORDER BY monetary_usd ASC) AS m_score
    FROM cust_txns
),
labeled AS (
    SELECT
        customer_id,
        frequency,
        monetary_usd,
        r_score,
        f_score,
        m_score,
        CASE
            WHEN r_score = 4 AND m_score >= 3 THEN 'Champions'
            WHEN r_score >= 3 AND m_score >= 3 THEN 'Loyal High-Value'
            WHEN r_score >= 3 AND m_score <= 2 THEN 'Promising'
            WHEN r_score = 2 AND m_score >= 3 THEN 'At Risk (High Value)'
            ELSE 'Needs Reactivation'
        END AS rfm_segment
    FROM scored
)
SELECT
    rfm_segment,
    COUNT(*) AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_pct,
    ROUND(AVG(frequency), 2) AS avg_txns,
    ROUND(AVG(monetary_usd), 2) AS avg_gmv_usd,
    ROUND(SUM(monetary_usd), 2) AS total_gmv_usd
FROM labeled
GROUP BY rfm_segment
ORDER BY total_gmv_usd DESC;
