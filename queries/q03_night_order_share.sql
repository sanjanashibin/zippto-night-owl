-- Q3. Share of orders since launch that are night orders (%).
-- Source : delivered_orders. Night = IST hour 0-3 (00:00 inclusive to 04:00 exclusive).
-- Numerator   : delivered orders since launch placed at night
-- Denominator : all delivered orders since launch

-- RESULT: primary
WITH since_launch AS (
    SELECT hour(ts_ist) < 4 AS is_night_order          -- hour() reads the IST wall clock (session TimeZone = Asia/Kolkata)
    FROM delivered_orders
    WHERE ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
)
SELECT count(*) FILTER (WHERE is_night_order)       AS night_orders,
       count(*) FILTER (WHERE NOT is_night_order)   AS day_orders,
       count(*)                                     AS all_orders_since_launch,
       100.0 * count(*) FILTER (WHERE is_night_order) / count(*) AS night_share_pct
FROM since_launch;
