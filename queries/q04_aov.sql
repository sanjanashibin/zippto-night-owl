-- Q4. Average order value (GMV) of night orders and of day orders since launch.
-- Source : delivered_orders. AOV = total GMV / number of delivered orders.
-- GMV here is the order value BEFORE discount and BEFORE refunds (gross), as the question says "(GMV)".

-- RESULT: primary
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
)
SELECT period,
       count(*)          AS orders,
       sum(gmv)          AS total_gmv,
       avg(gmv)          AS average_order_value
FROM since_launch
GROUP BY period
ORDER BY CASE WHEN period = 'Night' THEN 0 ELSE 1 END;
