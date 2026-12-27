-- Q12. Night orders per assigned user in the free-delivery and control groups since launch, and the % lift.
-- Source : experiment_customers (data/clean/experiment_customers.parquet): ONE ROW PER ASSIGNED CUSTOMER (42,000),
--          including customers who never ordered (they carry 0). The experiment assigned customers, not orders,
--          so the denominator is every assigned customer (intention-to-treat).
-- Rate   : night orders since launch / assigned customers in the group
-- Lift   : (free_delivery rate / control rate - 1) * 100
-- This is a descriptive rate, not a significance test (Stage 4 does confidence intervals and tests).

-- RESULT: by_group
SELECT experiment_group,
       count(*)                                                    AS assigned_customers,      -- denominator
       sum(night_orders_since_launch)                              AS night_orders,            -- numerator
       sum(night_orders_since_launch) * 1.0 / count(*)             AS night_orders_per_assigned_user,
       count(*) FILTER (WHERE night_orders_since_launch = 0)       AS customers_with_zero_night_orders,
       count(*) FILTER (WHERE night_orders_since_launch > 0)       AS customers_with_a_night_order
FROM experiment_customers
GROUP BY experiment_group
ORDER BY experiment_group;

-- RESULT: primary
WITH rates AS (
    SELECT experiment_group, sum(night_orders_since_launch) * 1.0 / count(*) AS rate
    FROM experiment_customers GROUP BY experiment_group
)
SELECT (SELECT rate FROM rates WHERE experiment_group = 'free_delivery') AS free_delivery_rate,
       (SELECT rate FROM rates WHERE experiment_group = 'control')       AS control_rate,
       ((SELECT rate FROM rates WHERE experiment_group = 'free_delivery')
        / (SELECT rate FROM rates WHERE experiment_group = 'control') - 1) * 100 AS lift_pct,
       (SELECT count(*) FROM experiment_customers)                       AS assigned_customers_in_table;

-- RESULT: contrast_purchasers_only_NOT_USED
-- For teaching only: the WRONG denominator (night buyers only). It answers a different question and hides
-- customers who were never tempted to order.
SELECT experiment_group,
       sum(night_orders_since_launch) * 1.0 / count(*) FILTER (WHERE night_orders_since_launch > 0) AS night_orders_per_night_buyer
FROM experiment_customers
GROUP BY experiment_group
ORDER BY experiment_group;
