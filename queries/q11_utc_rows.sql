-- Q11. How many raw rows have timestamps stamped in UTC?
-- Source : raw_orders (raw/orders.csv, all columns as text). Original timestamp representation: a trailing 'Z' means UTC.
-- Count  : ALL raw rows, so duplicates, test rows and refund rows are included (the question says "raw rows").

-- RESULT: primary
SELECT count(*) FILTER (WHERE created_at LIKE '%Z')  AS raw_rows_with_utc_timestamp,
       count(*)                                      AS raw_rows,
       100.0 * count(*) FILTER (WHERE created_at LIKE '%Z') / count(*) AS pct_of_raw_rows
FROM raw_orders;

-- RESULT: breakdown
-- context: where the UTC rows come from (and how many are duplicates / tests / refunds)
SELECT source_system,
       count(*) FILTER (WHERE created_at LIKE '%Z')                                         AS utc_rows,
       count(*) FILTER (WHERE created_at LIKE '%Z' AND is_test = 'True')                    AS utc_test_rows,
       count(*) FILTER (WHERE created_at LIKE '%Z' AND status = 'REFUNDED')                 AS utc_refund_rows,
       count(*) FILTER (WHERE created_at NOT LIKE '%Z')                                     AS rows_without_zone_marker
FROM raw_orders
GROUP BY source_system
ORDER BY source_system;
