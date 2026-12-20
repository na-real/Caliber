-- Monthly signup cohort performance & 30-day retention (CTEs + Window Functions)
WITH cohort_activity AS (
    SELECT
        cu.signup_cohort,
        cu.customer_tier,
        COUNT(DISTINCT cu.customer_id)                                AS cohort_size,
        SUM(ce.converted)                                             AS total_conversions,
        SUM(ce.retained_30d)                                          AS total_retained_30d,
        ROUND(SUM(ce.net_revenue_usd), 2)                             AS net_revenue_usd
    FROM customers cu
    JOIN experiment_assignments ea ON ea.customer_id = cu.customer_id
    JOIN conversion_events ce      ON ce.assignment_id = ea.assignment_id
    GROUP BY cu.signup_cohort, cu.customer_tier
),
cohort_totals AS (
    SELECT
        signup_cohort,
        SUM(cohort_size)        AS month_customers,
        SUM(total_conversions)  AS month_conversions,
        SUM(total_retained_30d) AS month_retained,
        SUM(net_revenue_usd)    AS month_net_rev
    FROM cohort_activity
    GROUP BY signup_cohort
)
SELECT
    signup_cohort,
    month_customers,
    month_conversions,
    ROUND(month_conversions * 100.0 / NULLIF(month_customers, 0), 2)    AS cvr_per_user_pct,
    ROUND(month_retained * 100.0 / NULLIF(month_conversions, 0), 1)     AS retention_30d_pct,
    ROUND(month_net_rev, 2)                                             AS net_revenue_usd,
    ROUND(month_net_rev / NULLIF(month_customers, 0), 2)                AS arpu_usd,
    ROUND(
        (month_net_rev - LAG(month_net_rev) OVER (ORDER BY signup_cohort))
        / NULLIF(LAG(month_net_rev) OVER (ORDER BY signup_cohort), 0) * 100.0,
        1
    )                                                                   AS mom_rev_change_pct,
    ROUND(SUM(month_net_rev) OVER (ORDER BY signup_cohort ROWS UNBOUNDED PRECEDING), 2)
                                                                        AS cumulative_net_rev_usd
FROM cohort_totals
ORDER BY signup_cohort;
