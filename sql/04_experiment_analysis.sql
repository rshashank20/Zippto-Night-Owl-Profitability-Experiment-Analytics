-- Zippto Night Owl: Module 4 experiment analysis (DuckDB dialect).
-- Run after sql/01_analytical_views.sql, from the repo root.
-- Intention-to-treat: every assigned customer appears exactly once in
-- customer_experiment, including customers with zero orders. The customer
-- is the unit of randomisation and of statistical inference.
-- Night = 00:00 <= IST < 04:00; since launch >= 2026-09-28 00:00 IST.
-- Variable contribution excludes the allocated (shared, fixed) night store
-- cost; accounting contribution includes it. Refund-adjusted variants are
-- sensitivities only. Refunds are attributed to the original order.

CREATE OR REPLACE VIEW assigned_customers AS
SELECT
    e.customer_id,
    e.experiment_group,
    CAST(e.assigned_at AS DATE) AS assigned_at,
    c.city AS customer_city,
    CAST(c.signup_date AS DATE) AS signup_date,
    DATE '2026-09-28' - CAST(c.signup_date AS DATE) AS tenure_days_at_launch
FROM read_csv_auto('data/raw/experiment_assignment.csv') e
LEFT JOIN read_csv_auto('data/raw/customers.csv') c
  ON c.customer_id = e.customer_id;

-- One row per assigned customer: pre-launch balance covariates plus
-- since-launch night/day outcomes (zero-filled for non-buyers).
CREATE OR REPLACE VIEW customer_experiment AS
WITH pre AS (
    SELECT customer_id,
           COUNT(*) AS pre_orders,
           SUM(gmv) AS pre_gmv
    FROM delivered_orders
    WHERE NOT since_launch
    GROUP BY customer_id
),
post AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (WHERE is_night)                    AS night_orders,
        COUNT(*) FILTER (WHERE NOT is_night)                AS day_orders,
        COALESCE(SUM(gmv) FILTER (WHERE is_night), 0)       AS night_gmv,
        COALESCE(SUM(gmv) FILTER (WHERE NOT is_night), 0)   AS day_gmv,
        COALESCE(SUM(delivery_fee) FILTER (WHERE is_night), 0) AS night_fees,
        COALESCE(SUM(contribution) FILTER (WHERE is_night), 0)
            AS night_contribution,
        COALESCE(SUM(contribution + allocated_store_cost)
                 FILTER (WHERE is_night), 0)                AS night_var_contribution,
        COALESCE(SUM(contribution_refund_adj + allocated_store_cost)
                 FILTER (WHERE is_night), 0)                AS night_var_contribution_refund_adj,
        COALESCE(SUM(contribution_refund_adj)
                 FILTER (WHERE is_night), 0)                AS night_contribution_refund_adj,
        COALESCE(SUM(contribution) FILTER (WHERE NOT is_night), 0)
            AS day_contribution,
        COALESCE(SUM(contribution_refund_adj)
                 FILTER (WHERE NOT is_night), 0)            AS day_contribution_refund_adj,
        COALESCE(SUM(allocated_store_cost) FILTER (WHERE is_night), 0)
            AS night_allocated_store_cost,
        COALESCE(SUM(refund_gmv) FILTER (WHERE is_night), 0) AS night_refund_gmv
    FROM order_contribution
    WHERE since_launch
    GROUP BY customer_id
)
SELECT
    a.customer_id,
    a.experiment_group,
    a.customer_city,
    a.signup_date,
    a.tenure_days_at_launch,
    COALESCE(pre.pre_orders, 0) AS pre_orders,
    COALESCE(pre.pre_gmv, 0.0)  AS pre_gmv,
    (COALESCE(pre.pre_orders, 0) > 0) AS pre_converted,
    COALESCE(p.night_orders, 0)  AS night_orders,
    COALESCE(p.day_orders, 0)    AS day_orders,
    COALESCE(p.night_gmv, 0.0)   AS night_gmv,
    COALESCE(p.day_gmv, 0.0)     AS day_gmv,
    COALESCE(p.night_fees, 0.0)  AS night_fees,
    COALESCE(p.night_contribution, 0.0) AS night_contribution,
    COALESCE(p.night_var_contribution, 0.0) AS night_var_contribution,
    COALESCE(p.night_var_contribution_refund_adj, 0.0)
        AS night_var_contribution_refund_adj,
    COALESCE(p.night_contribution_refund_adj, 0.0)
        AS night_contribution_refund_adj,
    COALESCE(p.day_contribution, 0.0) AS day_contribution,
    COALESCE(p.day_contribution_refund_adj, 0.0)
        AS day_contribution_refund_adj,
    COALESCE(p.night_allocated_store_cost, 0.0) AS night_allocated_store_cost,
    COALESCE(p.night_refund_gmv, 0.0) AS night_refund_gmv,
    (COALESCE(p.night_orders, 0) > 0) AS night_converted
FROM assigned_customers a
LEFT JOIN pre  ON pre.customer_id = a.customer_id
LEFT JOIN post p ON p.customer_id = a.customer_id;

-- Customer x post-launch week (1..8) panel, zero-filled: the full assigned
-- denominator is retained every week for the novelty analysis.
CREATE OR REPLACE VIEW customer_week_experiment AS
WITH weeks AS (
    SELECT w AS week_index,
           DATE '2026-09-28' + (w - 1) * INTERVAL 7 DAY AS week_start
    FROM range(1, 9) t(w)
),
weekly AS (
    SELECT
        customer_id,
        CAST(FLOOR((order_date - DATE '2026-09-28') / 7) + 1 AS INTEGER)
            AS week_index,
        COUNT(*) FILTER (WHERE is_night) AS night_orders,
        COALESCE(SUM(gmv) FILTER (WHERE is_night), 0) AS night_gmv,
        COALESCE(SUM(contribution + allocated_store_cost)
                 FILTER (WHERE is_night), 0) AS night_var_contribution
    FROM order_contribution
    WHERE since_launch
    GROUP BY customer_id, week_index
)
SELECT
    a.customer_id,
    a.experiment_group,
    w.week_index,
    w.week_start,
    COALESCE(y.night_orders, 0) AS night_orders,
    COALESCE(y.night_gmv, 0.0)  AS night_gmv,
    COALESCE(y.night_var_contribution, 0.0) AS night_var_contribution,
    (COALESCE(y.night_orders, 0) > 0) AS night_converted
FROM assigned_customers a
CROSS JOIN weeks w
LEFT JOIN weekly y
  ON y.customer_id = a.customer_id AND y.week_index = w.week_index;

-- Compliance: actual delivery fees charged, by group and band.
CREATE OR REPLACE VIEW fee_compliance AS
SELECT experiment_group, band, delivery_fee, COUNT(*) AS orders
FROM order_contribution
WHERE since_launch
GROUP BY experiment_group, band, delivery_fee;

-- Group scorecard inputs (customer-level means are computed in Python so
-- standard errors respect the customer as the unit of inference).
CREATE OR REPLACE VIEW experiment_group_totals AS
SELECT
    experiment_group,
    COUNT(*) AS assigned_customers,
    SUM(night_orders) AS night_orders,
    SUM(day_orders) AS day_orders,
    SUM(night_gmv) AS night_gmv,
    SUM(night_fees) AS night_fees,
    SUM(night_contribution) AS night_contribution,
    SUM(night_var_contribution) AS night_var_contribution,
    SUM(day_contribution) AS day_contribution,
    SUM(night_converted::INTEGER) AS night_buyers
FROM customer_experiment
GROUP BY experiment_group;
