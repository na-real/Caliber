-- Multi-stage marketing funnel with step-to-step drop-off and net revenue per exposed user
WITH funnel AS (
    SELECT
        c.campaign_id,
        c.short_name,
        ea.variant,
        COUNT(*)                 AS stage_assigned,
        SUM(ea.exposed)          AS stage_exposed,
        SUM(ce.viewed)           AS stage_viewed,
        SUM(ce.clicked)          AS stage_clicked,
        SUM(ce.converted)        AS stage_converted,
        SUM(ce.retained_30d)     AS stage_retained
    FROM campaigns c
    JOIN experiment_assignments ea ON ea.campaign_id = c.campaign_id
    JOIN conversion_events ce      ON ce.assignment_id = ea.assignment_id
    GROUP BY c.campaign_id, c.short_name, ea.variant
)
SELECT
    campaign_id,
    short_name,
    variant,
    stage_assigned,
    stage_exposed,
    stage_viewed,
    stage_clicked,
    stage_converted,
    stage_retained,
    ROUND(stage_exposed   * 100.0 / NULLIF(stage_assigned, 0), 1)  AS pct_exposed,
    ROUND(stage_viewed    * 100.0 / NULLIF(stage_exposed, 0), 1)   AS pct_view_from_exposed,
    ROUND(stage_clicked   * 100.0 / NULLIF(stage_viewed, 0), 1)    AS pct_click_from_view,
    ROUND(stage_converted * 100.0 / NULLIF(stage_clicked, 0), 1)   AS pct_conv_from_click,
    ROUND(stage_retained  * 100.0 / NULLIF(stage_converted, 0), 1) AS pct_retain_from_conv
FROM funnel
ORDER BY campaign_id, variant;
