-- Q2. Net GMV (GMV minus refunds) by city since launch, ranked.
-- Sources: delivered_orders  (GMV of delivered orders)
--          refunds_by_order  (one row per refunded ORIGINAL order; refund_amount_total is positive rupees)
-- Filter : since launch = ts_ist >= 2026-09-28 00:00 IST.
--          A refund counts when its ORIGINAL order is since launch (original_ts_ist), never the refund's own time.
-- Net GMV = delivered GMV - refunded GMV (cancelled orders and test orders are not in either table).

-- RESULT: primary
WITH gmv_by_city AS (
    SELECT city, count(*) AS delivered_orders, sum(gmv) AS gmv
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY city
),
refunds_by_city AS (
    SELECT city, count(*) AS refunded_orders, sum(refund_amount_total) AS refunded_gmv
    FROM refunds_by_order
    WHERE original_ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
    GROUP BY city
)
SELECT RANK() OVER (ORDER BY g.gmv - coalesce(r.refunded_gmv, 0) DESC) AS net_gmv_rank,
       g.city,
       g.delivered_orders,
       g.gmv                                   AS gmv,
       coalesce(r.refunded_orders, 0)          AS refunded_orders,
       coalesce(r.refunded_gmv, 0)             AS refunded_gmv,
       g.gmv - coalesce(r.refunded_gmv, 0)     AS net_gmv
FROM gmv_by_city g
LEFT JOIN refunds_by_city r USING (city)
ORDER BY net_gmv_rank;
