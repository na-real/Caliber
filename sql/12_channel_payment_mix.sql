-- Payment Method Mix by Campaign & Experiment Variant
-- Highlights Pay Later adoption shift in CMP-02 (Pay Later Reminder Email).

WITH mix AS (
    SELECT
        pt.campaign_id,
        ea.variant,
        pt.payment_method,
        COUNT(*) AS txns,
        SUM(pt.amount_usd) AS gmv_usd
    FROM payment_transactions pt
    JOIN experiment_assignments ea ON ea.assignment_id = pt.assignment_id
    WHERE pt.transaction_status = 'succeeded'
    GROUP BY pt.campaign_id, ea.variant, pt.payment_method
)
SELECT
    campaign_id,
    variant,
    payment_method,
    txns,
    ROUND(100.0 * txns / SUM(txns) OVER (PARTITION BY campaign_id, variant), 2) AS method_share_pct,
    ROUND(gmv_usd, 2) AS gmv_usd,
    ROUND(gmv_usd / NULLIF(txns, 0), 2) AS avg_ticket_usd
FROM mix
ORDER BY campaign_id, variant, method_share_pct DESC;
