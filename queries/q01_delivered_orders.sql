-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
-- Source : delivered_orders  (data/clean/delivered_orders.parquet)
--          one row per genuine delivered order: duplicates removed, test orders excluded,
--          refund rows and cancelled orders live in other tables.
-- Filter : none by date (all 16 weeks). status = 'DELIVERED' is repeated here as a safety net.

-- RESULT: primary
SELECT count(*)                  AS delivered_orders,
       count(DISTINCT order_id)  AS distinct_order_ids,      -- must equal delivered_orders
       min(ts_ist)               AS first_order_ist,
       max(ts_ist)               AS last_order_ist
FROM delivered_orders
WHERE status = 'DELIVERED';

-- RESULT: by_week
-- context: orders per challenge week (week 1 starts Mon 3 Aug 2026; night service starts in week 9)
SELECT week, count(*) AS delivered_orders
FROM delivered_orders
GROUP BY week
ORDER BY week;
