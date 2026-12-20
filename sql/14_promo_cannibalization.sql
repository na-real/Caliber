-- Promotional Discount Efficiency & Cannibalization Proxy by Customer Tier

SELECT
    cu.customer_tier,
    ce.campaign_id,
    SUM(ce.converted) AS conversions,
    ROUND(SUM(ce.order_value_usd), 2) AS gmv_usd,
    ROUND(SUM(ce.discount_usd), 2) AS promo_cost_usd,
    ROUND(SUM(ce.net_revenue_usd), 2) AS net_revenue_usd,
    ROUND(100.0 * SUM(ce.discount_usd) / NULLIF(SUM(ce.order_value_usd), 0), 2) AS discount_to_gmv_pct,
    ROUND(SUM(ce.net_revenue_usd) / NULLIF(SUM(ce.converted), 0), 2) AS net_margin_per_order_usd
FROM conversion_events ce
JOIN customers cu ON cu.customer_id = ce.customer_id
WHERE ce.converted = 1
GROUP BY cu.customer_tier, ce.campaign_id
ORDER BY ce.campaign_id, net_margin_per_order_usd DESC;
