-- Q9. Refund rate = refunded GMV as % of GMV, for night and day orders since launch.
-- Sources: delivered_orders (GMV), refunds_by_order (refunded GMV, one row per refunded ORIGINAL order)
-- Classification: by the ORIGINAL order's IST time (original_ts_ist). Refund rows are stamped 6 hours after the
-- order, so using the refund's own time would move many refunds across the night/day line and the launch cutoff.
-- Numerator   : refunded GMV of since-launch originals in that period
-- Denominator : GMV of delivered orders since launch in that period

-- RESULT: primary
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),
gmv AS (
    SELECT period, count(*) AS delivered_orders, sum(gmv) AS gmv
    FROM since_launch
    GROUP BY period
),
refunds AS (
    SELECT CASE WHEN hour(original_ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period,
           count(*) AS refunded_orders, sum(refund_amount_total) AS refunded_gmv
    FROM refunds_by_order
    WHERE original_ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY period
)
SELECT g.period, g.delivered_orders, g.gmv, coalesce(r.refunded_orders, 0) AS refunded_orders,
       coalesce(r.refunded_gmv, 0) AS refunded_gmv,
       100.0 * coalesce(r.refunded_gmv, 0) / g.gmv AS refund_rate_pct
FROM gmv g LEFT JOIN refunds r USING (period)
ORDER BY CASE WHEN g.period = 'Night' THEN 0 ELSE 1 END;

-- RESULT: sensitivity_refund_own_timestamp
-- NOT the definition: what the rate would look like if refunds were classified by the refund row's own timestamp
WITH refund_rows AS (
    SELECT CASE WHEN hour(refund_ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period, sum(refund_amount) AS refunded_gmv
    FROM refunds_unique
    WHERE refund_ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY period
),
gmv AS (
    SELECT CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS band, sum(gmv) AS gmv
    FROM delivered_orders WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30' GROUP BY 1
)
SELECT g.band AS period, coalesce(r.refunded_gmv, 0) AS refunded_gmv_by_refund_time,
       100.0 * coalesce(r.refunded_gmv, 0) / g.gmv AS refund_rate_pct_by_refund_time
FROM gmv g LEFT JOIN refund_rows r ON r.period = g.band
ORDER BY CASE WHEN g.band = 'Night' THEN 0 ELSE 1 END;
