-- Q5. On-time % (delivered within the promised minutes) for night and day orders since launch.
-- Source : delivered_orders. On time  <=>  delivered_minutes <= promised_minutes  (equal counts as on time).
-- Denominator: delivered orders since launch that HAVE a delivered_minutes value (the count of missing values is shown).
-- CAVEAT : night orders promise 15 minutes, day orders 10, so the two percentages are measured against different promises.

-- RESULT: primary
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
)
SELECT period,
       count(*)                                          AS orders_since_launch,
       count(delivered_minutes)                          AS orders_with_delivery_time,   -- denominator
       count(*) - count(delivered_minutes)               AS orders_missing_delivery_time,
       count(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,  -- numerator
       100.0 * count(*) FILTER (WHERE delivered_minutes <= promised_minutes) / count(delivered_minutes) AS on_time_pct
FROM since_launch
GROUP BY period
ORDER BY CASE WHEN period = 'Night' THEN 0 ELSE 1 END;

-- RESULT: promised_minutes_mix
-- context: what each period promised
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
)
SELECT period, promised_minutes, count(*) AS orders
FROM since_launch
GROUP BY period, promised_minutes
ORDER BY period, promised_minutes;

-- RESULT: sensitivity_strictly_faster
-- sensitivity: if "within the promised minutes" were read as STRICTLY less than the promise
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
)
SELECT period,
       100.0 * count(*) FILTER (WHERE delivered_minutes < promised_minutes) / count(delivered_minutes) AS on_time_pct_strict,
       100.0 * count(*) FILTER (WHERE delivered_minutes = promised_minutes) / count(delivered_minutes) AS exactly_at_promise_pct
FROM since_launch
GROUP BY period
ORDER BY CASE WHEN period = 'Night' THEN 0 ELSE 1 END;
