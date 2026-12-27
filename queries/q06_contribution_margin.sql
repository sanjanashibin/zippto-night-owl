-- Q6. Contribution margin per order, night vs day, since launch.
-- Sources: delivered_orders   per-order net_revenue, rider_cost, packaging_cost
--          store_night_costs  the FULL grid of eligible store-nights (16 stores x 56 nights = 896), incl. empty ones
-- Definitions (approved):
--   net_revenue         = 0.22 * (GMV - discount) + delivery_fee        (already on each order row)
--   rider_cost          = cost for the order's IST hour (cost_rider_by_hour.csv)
--   packaging_cost      = Rs7 per delivered order
--   night store cost    = Rs2,300 per eligible store-night, charged to NIGHT orders only. The total comes straight
--                         from the grid, so store-nights with zero orders are included by construction.
--   contribution margin = net_revenue - rider_cost - packaging_cost - night store cost
-- PRIMARY = no refund adjustment. Refund scenarios are in the sensitivity results below and are NOT the definition.

CREATE OR REPLACE TEMP VIEW q06_margin AS
WITH since_launch AS (
    -- delivered_orders already has a stored `period` column; EXCLUDE it and recompute night/day from ts_ist (IST wall clock)
    SELECT * EXCLUDE (period), CASE WHEN hour(ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),
by_period AS (
    SELECT period,
           count(*)                  AS orders,
           sum(gmv)                  AS gmv,
           sum(net_revenue)          AS net_revenue,
           sum(rider_cost)           AS rider_cost,
           sum(packaging_cost)       AS packaging_cost,
           sum(store_cost_alloc)     AS store_cost_allocated_to_orders
    FROM since_launch
    GROUP BY period
),
grid AS (
    SELECT sum(fixed_cost)                                AS all_store_nights_cost,
           count(*)                                       AS eligible_store_nights,
           count(*) FILTER (WHERE is_zero_order)          AS zero_order_store_nights
    FROM store_night_costs
)
SELECT b.period, b.orders, b.gmv, b.net_revenue, b.rider_cost, b.packaging_cost,
       b.store_cost_allocated_to_orders,
       CASE WHEN b.period = 'Night' THEN g.all_store_nights_cost ELSE 0 END AS store_night_cost,
       g.eligible_store_nights, g.zero_order_store_nights
FROM by_period b CROSS JOIN grid g;

-- RESULT: primary
SELECT period, orders,
       net_revenue, rider_cost, packaging_cost, store_night_cost,
       net_revenue - rider_cost - packaging_cost - store_night_cost                   AS total_contribution_margin,
       (net_revenue - rider_cost - packaging_cost - store_night_cost) / orders        AS margin_per_order,
       net_revenue / orders AS net_revenue_per_order, rider_cost / orders AS rider_cost_per_order,
       packaging_cost / orders AS packaging_per_order, store_night_cost / orders AS store_night_cost_per_order
FROM q06_margin
ORDER BY CASE WHEN period = 'Night' THEN 0 ELSE 1 END;

-- RESULT: overall
SELECT sum(orders) AS orders,
       sum(net_revenue - rider_cost - packaging_cost - store_night_cost) AS total_contribution_margin,
       sum(net_revenue - rider_cost - packaging_cost - store_night_cost) / sum(orders) AS margin_per_order
FROM q06_margin;

-- RESULT: fixed_cost_reconciliation
-- the grid total (all eligible store-nights) must equal what was allocated to orders + the cost of empty store-nights
SELECT (SELECT sum(fixed_cost) FROM store_night_costs)                          AS grid_total_fixed_cost,
       (SELECT sum(store_cost_alloc) FROM delivered_orders WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30') AS allocated_to_orders,
       (SELECT sum(unallocated_zero_night_cost) FROM store_night_costs)         AS cost_of_empty_store_nights,
       (SELECT count(*) FROM store_night_costs)                                  AS eligible_store_nights,
       (SELECT count(*) FROM store_night_costs WHERE is_zero_order)              AS zero_order_store_nights;

-- RESULT: sensitivity_refund
-- Refund SENSITIVITY (not the definition). Refunded GMV is assigned to night/day by the ORIGINAL order's time.
--   A = primary (no refund adjustment)
--   B = margin minus 22% of refunded GMV  (loses only the gross margin on the refunded goods; assumes goods/charges otherwise recovered)
--   C = margin minus 100% of refunded GMV (the whole refunded amount is lost money)
WITH refunds AS (
    SELECT CASE WHEN hour(original_ts_ist) < 4 THEN 'Night' ELSE 'Day' END AS period,
           count(*) AS refunded_orders, sum(refund_amount_total) AS refunded_gmv
    FROM refunds_by_order
    WHERE original_ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY period
)
SELECT m.period, m.orders, coalesce(r.refunded_orders, 0) AS refunded_orders, coalesce(r.refunded_gmv, 0) AS refunded_gmv,
       (m.net_revenue - m.rider_cost - m.packaging_cost - m.store_night_cost) / m.orders AS scenario_A_primary_margin_per_order,
       (m.net_revenue - m.rider_cost - m.packaging_cost - m.store_night_cost - 0.22 * coalesce(r.refunded_gmv, 0)) / m.orders AS scenario_B_margin_per_order,
       (m.net_revenue - m.rider_cost - m.packaging_cost - m.store_night_cost - 1.00 * coalesce(r.refunded_gmv, 0)) / m.orders AS scenario_C_margin_per_order
FROM q06_margin m LEFT JOIN refunds r USING (period)
ORDER BY CASE WHEN m.period = 'Night' THEN 0 ELSE 1 END;
