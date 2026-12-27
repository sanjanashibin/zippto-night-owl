-- Q8. Night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
-- Source : delivered_orders (since launch). One row per customer, then count their orders.
-- PRIMARY      : customers with >= 2 NIGHT orders / customers with >= 1 night order.
-- SENSITIVITY  : among the same night customers, customers with >= 2 orders of ANY kind (night or day) since launch.

-- RESULT: primary
WITH customer_orders AS (
    SELECT customer_id,
           count(*) FILTER (WHERE hour(ts_ist) < 4) AS night_orders,
           count(*)                                 AS all_orders
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY customer_id
),
night_customers AS (SELECT * FROM customer_orders WHERE night_orders >= 1)
SELECT count(*)                                         AS night_customers,                 -- denominator
       count(*) FILTER (WHERE night_orders >= 2)        AS repeat_night_customers,          -- numerator
       100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*) AS night_repeat_rate_pct
FROM night_customers;

-- RESULT: sensitivity_any_orders
WITH customer_orders AS (
    SELECT customer_id,
           count(*) FILTER (WHERE hour(ts_ist) < 4) AS night_orders,
           count(*)                                 AS all_orders
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY customer_id
),
night_customers AS (SELECT * FROM customer_orders WHERE night_orders >= 1)
SELECT count(*)                                        AS night_customers,
       count(*) FILTER (WHERE all_orders >= 2)         AS night_customers_with_2plus_orders_of_any_kind,
       100.0 * count(*) FILTER (WHERE all_orders >= 2) / count(*) AS pct_2plus_any_orders
FROM night_customers;

-- RESULT: distribution
-- context: how many night orders each night customer placed
WITH customer_orders AS (
    SELECT customer_id, count(*) FILTER (WHERE hour(ts_ist) < 4) AS night_orders
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY customer_id
)
SELECT least(night_orders, 5) AS night_orders_capped_at_5, count(*) AS customers
FROM customer_orders WHERE night_orders >= 1
GROUP BY 1 ORDER BY 1;
