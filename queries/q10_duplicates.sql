-- Q10. How many duplicate order rows did you remove?
-- Source : dup_log  (data/audit/duplicate_removal_log.csv, written by src/clean.py: one row per REMOVED row)
--          raw_orders (raw/orders.csv, read as text) for an independent count straight from the raw file.
-- Count  : EXCESS rows (rows - unique order_ids), not duplicate groups. Every duplicated id appears exactly twice,
--          so groups = excess rows here (shown below to prove it).
-- Primary count removes duplicates from ALL raw rows, so it INCLUDES 123 refund rows and 17 test rows;
-- the figure without the test rows is shown as a disclosed alternative.

-- RESULT: primary
SELECT count(*)                                            AS duplicate_rows_removed,
       count(DISTINCT order_id)                            AS duplicate_groups,
       count(*) FILTER (WHERE reason LIKE 'exact copy%')   AS exact_copies,
       count(*) FILTER (WHERE reason LIKE 'same order re-stamped%') AS restamped_copies,
       count(*) FILTER (WHERE is_refund_row)               AS of_which_refund_rows,
       count(*) FILTER (WHERE is_test_row)                 AS of_which_test_rows,
       count(*) FILTER (WHERE NOT is_test_row)             AS excluding_test_rows
FROM dup_log;

-- RESULT: raw_cross_check
-- independent: straight from the raw file, no cleaning code involved
SELECT count(*)                           AS raw_rows,
       count(DISTINCT order_id)           AS unique_order_ids,
       count(*) - count(DISTINCT order_id) AS excess_duplicate_rows
FROM raw_orders;
