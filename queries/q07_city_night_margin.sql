-- Q7. Which city has the most negative contribution margin per night order?
-- Sources: delivered_orders (night orders since launch), store_night_costs (fixed cost per city, all 224 store-nights each)
-- Same definition as Q6, restricted to NIGHT orders and split by city. The city's store cost is the sum of the
-- fixed cost of ITS 4 night-enabled stores x 56 nights, including store-nights with no orders.
-- Rank 1 = most negative margin per night order. Nothing is assumed in advance: all four cities are ranked.

CREATE OR REPLACE TEMP VIEW q07_city AS
WITH night_orders AS (
    SELECT city, count(*) AS night_orders, sum(gmv) AS gmv, sum(net_revenue) AS net_revenue,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30' AND hour(ts_ist) < 4
    GROUP BY city
),
grid AS (
    SELECT city, sum(fixed_cost) AS store_night_cost, count(*) AS eligible_store_nights,
           count(*) FILTER (WHERE is_zero_order) AS zero_order_store_nights
    FROM store_night_costs
    GROUP BY city
),
refunds AS (
    SELECT city, sum(refund_amount_total) AS refunded_gmv
    FROM refunds_by_order
    WHERE original_ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30' AND hour(original_ts_ist) < 4
    GROUP BY city
)
SELECT n.city, n.night_orders, n.gmv, n.net_revenue, n.rider_cost, n.packaging_cost,
       g.store_night_cost, g.eligible_store_nights, g.zero_order_store_nights,
       coalesce(r.refunded_gmv, 0) AS refunded_gmv,
       n.net_revenue - n.rider_cost - n.packaging_cost - g.store_night_cost AS total_margin
FROM night_orders n
JOIN grid g USING (city)
LEFT JOIN refunds r USING (city);

-- RESULT: primary
SELECT RANK() OVER (ORDER BY total_margin / night_orders ASC) AS rank_most_negative_first,
       city, night_orders, net_revenue, rider_cost, packaging_cost, store_night_cost, eligible_store_nights, zero_order_store_nights, total_margin,
       total_margin / night_orders       AS margin_per_night_order,
       store_night_cost / night_orders   AS store_night_cost_per_night_order
FROM q07_city
ORDER BY rank_most_negative_first;

-- RESULT: sensitivity_refund
-- Scenario B = minus 22% of refunded GMV, scenario C = minus 100% (labelled sensitivities, see Q6).
SELECT city, night_orders, refunded_gmv,
       total_margin / night_orders                                   AS A_primary,
       (total_margin - 0.22 * refunded_gmv) / night_orders           AS B_minus_22pct_refunds,
       (total_margin - 1.00 * refunded_gmv) / night_orders           AS C_minus_100pct_refunds,
       RANK() OVER (ORDER BY total_margin / night_orders ASC)                         AS rank_A,
       RANK() OVER (ORDER BY (total_margin - 0.22 * refunded_gmv) / night_orders ASC) AS rank_B,
       RANK() OVER (ORDER BY (total_margin - 1.00 * refunded_gmv) / night_orders ASC) AS rank_C
FROM q07_city
ORDER BY rank_A;
