-- Top 25 Customers by Total Net Revenue & Completed Transactions

WITH customer_ltv AS (
    SELECT
        cu.customer_id,
        cu.region,
        cu.device_type,
        cu.customer_tier,
        cu.acquisition_src,
        COUNT(DISTINCT ce.campaign_id) AS campaigns_touched,
        SUM(ce.converted) AS completed_orders,
        ROUND(SUM(ce.order_value_usd), 2) AS total_gmv_usd,
        ROUND(SUM(ce.net_revenue_usd), 2) AS total_net_revenue_usd
    FROM customers cu
    JOIN conversion_events ce ON ce.customer_id = cu.customer_id
    WHERE ce.converted = 1
    GROUP BY cu.customer_id, cu.region, cu.device_type, cu.customer_tier, cu.acquisition_src
),
ranked AS (
    SELECT
        *,
        DENSE_RANK() OVER (ORDER BY total_net_revenue_usd DESC) AS revenue_rank
    FROM customer_ltv
)
SELECT *
FROM ranked
WHERE revenue_rank <= 25
ORDER BY revenue_rank, customer_id;
