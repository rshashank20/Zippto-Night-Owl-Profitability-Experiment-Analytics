-- Zippto Night Owl: Bonus 1 -- daytime customer behaviour (DuckDB dialect).
-- Run after sql/01_analytical_views.sql, from the repo root.
--
-- Question: do customers who order at night after launch behave
-- differently in the daytime (04:00-24:00 IST) from customers who only
-- order in the daytime?
--
-- Cohorts are defined by POST-LAUNCH behaviour, so they are self-selected,
-- not randomised: every contrast in this file is descriptive and must not
-- be read as the causal effect of night ordering. Note the mechanical
-- asymmetry: day_only customers have a post daytime order by definition
-- (post active share 100%), while night users may have zero post daytime
-- orders, so headline post gaps mix that extensive margin with intensity
-- among daytime-active customers (see the sensitivity in
-- src/customer_behaviour.py). The randomised
-- free-delivery experiment (sql/04) is the causal design for the fee
-- waiver; it does not identify the effect of launching night service,
-- which both experiment arms received.
--
-- Windows (verified against delivered data: 2026-08-03 .. 2026-11-22):
--   pre  = 2026-08-03 .. 2026-09-27 inclusive (56 days, 8 weeks)
--   post = 2026-09-28 .. 2026-11-22 inclusive (56 days, 8 weeks; launch
--          2026-09-28). Night = 00:00 <= IST < 04:00; day = the rest.
--   There are no delivered night orders before launch in the clean data.
-- Contribution comes from order_contribution (sql/01): exactly
-- 0.22 * (gmv - discount) + delivery_fee - rider_cost(hour) - 7
-- - allocated night store cost (Rs 2,300 per store-night, post-launch
-- night orders only; daytime orders carry no allocated store cost).
-- Denominators are cohort customers (zero-order customers in a period
-- stay in), never orders, except AOV / contribution per order which are
-- ratios of totals. The assigned universe (42,000) partitions into
-- night_user + day_only + neither (no post-launch delivered order).

-- One row per assigned customer with their post-launch cohort.
CREATE OR REPLACE VIEW cb_cohorts AS
WITH post AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (WHERE is_night)     AS post_night_orders,
        COUNT(*) FILTER (WHERE NOT is_night) AS post_day_orders
    FROM order_contribution
    WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    COALESCE(p.post_night_orders, 0) AS post_night_orders,
    COALESCE(p.post_day_orders, 0)   AS post_day_orders,
    CASE
        WHEN COALESCE(p.post_night_orders, 0) > 0 THEN 'night_user'
        WHEN COALESCE(p.post_day_orders, 0) > 0   THEN 'day_only'
        ELSE 'neither'
    END AS cohort
FROM experiment_assignments e
LEFT JOIN post p ON p.customer_id = e.customer_id;

-- One row per assigned customer: pre/post daytime aggregates (zero-filled)
-- plus post-launch night aggregates for cohort description. The customer
-- is the unit of inference for the bootstrap in src/customer_behaviour.py.
CREATE OR REPLACE VIEW cb_customer_daytime AS
WITH agg AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (
            WHERE order_date BETWEEN DATE '2026-08-03' AND DATE '2026-09-27'
              AND NOT is_night) AS pre_day_orders,
        COALESCE(SUM(gmv) FILTER (
            WHERE order_date BETWEEN DATE '2026-08-03' AND DATE '2026-09-27'
              AND NOT is_night), 0) AS pre_day_gmv,
        COALESCE(SUM(contribution) FILTER (
            WHERE order_date BETWEEN DATE '2026-08-03' AND DATE '2026-09-27'
              AND NOT is_night), 0) AS pre_day_contribution,
        COUNT(*) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND NOT is_night) AS post_day_orders,
        COALESCE(SUM(gmv) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND NOT is_night), 0) AS post_day_gmv,
        COALESCE(SUM(contribution) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND NOT is_night), 0) AS post_day_contribution,
        COUNT(*) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND is_night) AS post_night_orders,
        COALESCE(SUM(gmv) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND is_night), 0) AS post_night_gmv,
        COALESCE(SUM(contribution) FILTER (
            WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22'
              AND is_night), 0) AS post_night_contribution
    FROM order_contribution
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.experiment_group,
    c.cohort,
    COALESCE(a.pre_day_orders, 0)        AS pre_day_orders,
    COALESCE(a.pre_day_gmv, 0.0)         AS pre_day_gmv,
    COALESCE(a.pre_day_contribution, 0.0)  AS pre_day_contribution,
    COALESCE(a.post_day_orders, 0)       AS post_day_orders,
    COALESCE(a.post_day_gmv, 0.0)        AS post_day_gmv,
    COALESCE(a.post_day_contribution, 0.0) AS post_day_contribution,
    COALESCE(a.post_night_orders, 0)     AS post_night_orders,
    COALESCE(a.post_night_gmv, 0.0)      AS post_night_gmv,
    COALESCE(a.post_night_contribution, 0.0) AS post_night_contribution
FROM cb_cohorts c
LEFT JOIN agg a ON a.customer_id = c.customer_id;

-- Customer x period x week daytime panel, zero-filled (weeks are 7-day
-- blocks from each window start; post week 1 starts at launch).
CREATE OR REPLACE VIEW cb_customer_week_daytime AS
WITH weeks AS (
    SELECT 'pre' AS period, w AS week_index,
           DATE '2026-08-03' + (w - 1) * INTERVAL 7 DAY AS week_start
    FROM range(1, 9) t(w)
    UNION ALL
    SELECT 'post' AS period, w AS week_index,
           DATE '2026-09-28' + (w - 1) * INTERVAL 7 DAY AS week_start
    FROM range(1, 9) t(w)
),
weekly AS (
    SELECT
        customer_id,
        CASE WHEN order_date < DATE '2026-09-28' THEN 'pre' ELSE 'post' END
            AS period,
        CAST(FLOOR((order_date
                    - CASE WHEN order_date < DATE '2026-09-28'
                           THEN DATE '2026-08-03' ELSE DATE '2026-09-28' END)
                   / 7) + 1 AS INTEGER) AS week_index,
        COUNT(*) AS day_orders,
        SUM(gmv) AS day_gmv,
        SUM(contribution) AS day_contribution
    FROM order_contribution
    WHERE NOT is_night
      AND order_date BETWEEN DATE '2026-08-03' AND DATE '2026-11-22'
    GROUP BY customer_id, period, week_index
)
SELECT
    c.customer_id,
    c.cohort,
    w.period,
    w.week_index,
    CAST(w.week_start AS DATE) AS week_start,
    COALESCE(y.day_orders, 0)       AS day_orders,
    COALESCE(y.day_gmv, 0.0)        AS day_gmv,
    COALESCE(y.day_contribution, 0.0) AS day_contribution
FROM cb_cohorts c
CROSS JOIN weeks w
LEFT JOIN weekly y
  ON y.customer_id = c.customer_id
 AND y.period = w.period
 AND y.week_index = w.week_index;

-- @query cohort_counts
SELECT
    cohort,
    COUNT(*) AS customers,
    COUNT(*) * 1.0 / (SELECT COUNT(*) FROM cb_cohorts) AS share_of_assigned,
    SUM(post_night_orders) AS post_night_orders,
    AVG(post_night_orders) AS night_orders_per_customer,
    SUM(post_day_orders) AS post_day_orders,
    AVG(post_day_orders) AS post_day_orders_per_customer,
    COUNT(*) FILTER (WHERE post_day_orders > 0) AS with_post_day_order,
    COUNT(*) FILTER (WHERE post_day_orders >= 2) AS post_day_repeat_customers
FROM cb_customer_daytime
GROUP BY cohort
ORDER BY CASE cohort WHEN 'night_user' THEN 1 WHEN 'day_only' THEN 2 ELSE 3 END;

-- @query daytime_metrics_by_cohort_period
SELECT cohort, 'pre' AS period, COUNT(*) AS customers,
       SUM(pre_day_orders) AS day_orders,
       AVG(pre_day_orders) AS day_orders_per_customer,
       SUM(pre_day_gmv) AS day_gmv,
       AVG(pre_day_gmv) AS day_gmv_per_customer,
       SUM(pre_day_gmv) / NULLIF(SUM(pre_day_orders), 0) AS aov,
       SUM(pre_day_contribution) AS day_contribution,
       AVG(pre_day_contribution) AS day_contribution_per_customer,
       SUM(pre_day_contribution) / NULLIF(SUM(pre_day_orders), 0)
           AS day_contribution_per_order,
       COUNT(*) FILTER (WHERE pre_day_orders > 0) AS active_day_customers,
       AVG(CASE WHEN pre_day_orders > 0 THEN 1.0 ELSE 0.0 END)
           AS active_day_share,
       COUNT(*) FILTER (WHERE pre_day_orders >= 2) AS repeat_customers,
       AVG(CASE WHEN pre_day_orders >= 2 THEN 1.0 ELSE 0.0 END)
           AS repeat_rate
FROM cb_customer_daytime
GROUP BY cohort
UNION ALL
SELECT cohort, 'post' AS period, COUNT(*) AS customers,
       SUM(post_day_orders) AS day_orders,
       AVG(post_day_orders) AS day_orders_per_customer,
       SUM(post_day_gmv) AS day_gmv,
       AVG(post_day_gmv) AS day_gmv_per_customer,
       SUM(post_day_gmv) / NULLIF(SUM(post_day_orders), 0) AS aov,
       SUM(post_day_contribution) AS day_contribution,
       AVG(post_day_contribution) AS day_contribution_per_customer,
       SUM(post_day_contribution) / NULLIF(SUM(post_day_orders), 0)
           AS day_contribution_per_order,
       COUNT(*) FILTER (WHERE post_day_orders > 0) AS active_day_customers,
       AVG(CASE WHEN post_day_orders > 0 THEN 1.0 ELSE 0.0 END)
           AS active_day_share,
       COUNT(*) FILTER (WHERE post_day_orders >= 2) AS repeat_customers,
       AVG(CASE WHEN post_day_orders >= 2 THEN 1.0 ELSE 0.0 END)
           AS repeat_rate
FROM cb_customer_daytime
GROUP BY cohort
ORDER BY period DESC, cohort;

-- @query weekly_daytime_trends
SELECT
    period,
    week_index,
    week_start,
    cohort,
    COUNT(*) AS customers,
    SUM(day_orders) AS day_orders,
    AVG(day_orders) AS day_orders_per_cohort_customer,
    SUM(day_gmv) AS day_gmv,
    AVG(day_gmv) AS day_gmv_per_cohort_customer,
    SUM(day_contribution) AS day_contribution,
    AVG(day_contribution) AS day_contribution_per_cohort_customer,
    COUNT(*) FILTER (WHERE day_orders > 0) AS active_day_customers,
    AVG(CASE WHEN day_orders > 0 THEN 1.0 ELSE 0.0 END) AS active_day_share
FROM cb_customer_week_daytime
GROUP BY period, week_index, week_start, cohort
ORDER BY period DESC, week_index, cohort;

-- Point estimates only; customer-level bootstrap CIs are computed in
-- src/customer_behaviour.py (same resampled customers pre and post, so
-- change and diff-in-diff keep the within-customer pairing).
-- @query change_and_diff_in_diff
WITH m AS (
    SELECT cohort,
           AVG(pre_day_orders) AS pre_orders,
           AVG(post_day_orders) AS post_orders,
           AVG(pre_day_gmv) AS pre_gmv,
           AVG(post_day_gmv) AS post_gmv,
           SUM(pre_day_gmv) / NULLIF(SUM(pre_day_orders), 0) AS pre_aov,
           SUM(post_day_gmv) / NULLIF(SUM(post_day_orders), 0) AS post_aov,
           AVG(pre_day_contribution) AS pre_contrib,
           AVG(post_day_contribution) AS post_contrib,
           AVG(CASE WHEN pre_day_orders >= 2 THEN 1.0 ELSE 0.0 END)
               AS pre_repeat,
           AVG(CASE WHEN post_day_orders >= 2 THEN 1.0 ELSE 0.0 END)
               AS post_repeat
    FROM cb_customer_daytime
    WHERE cohort IN ('night_user', 'day_only')
    GROUP BY cohort
),
p AS (
    SELECT
        MAX(CASE WHEN cohort = 'night_user' THEN pre_orders END)  AS n_pre_o,
        MAX(CASE WHEN cohort = 'night_user' THEN post_orders END) AS n_post_o,
        MAX(CASE WHEN cohort = 'day_only' THEN pre_orders END)    AS d_pre_o,
        MAX(CASE WHEN cohort = 'day_only' THEN post_orders END)   AS d_post_o,
        MAX(CASE WHEN cohort = 'night_user' THEN pre_gmv END)     AS n_pre_g,
        MAX(CASE WHEN cohort = 'night_user' THEN post_gmv END)    AS n_post_g,
        MAX(CASE WHEN cohort = 'day_only' THEN pre_gmv END)       AS d_pre_g,
        MAX(CASE WHEN cohort = 'day_only' THEN post_gmv END)      AS d_post_g,
        MAX(CASE WHEN cohort = 'night_user' THEN pre_aov END)     AS n_pre_a,
        MAX(CASE WHEN cohort = 'night_user' THEN post_aov END)    AS n_post_a,
        MAX(CASE WHEN cohort = 'day_only' THEN pre_aov END)       AS d_pre_a,
        MAX(CASE WHEN cohort = 'day_only' THEN post_aov END)      AS d_post_a,
        MAX(CASE WHEN cohort = 'night_user' THEN pre_contrib END)  AS n_pre_c,
        MAX(CASE WHEN cohort = 'night_user' THEN post_contrib END) AS n_post_c,
        MAX(CASE WHEN cohort = 'day_only' THEN pre_contrib END)    AS d_pre_c,
        MAX(CASE WHEN cohort = 'day_only' THEN post_contrib END)   AS d_post_c,
        MAX(CASE WHEN cohort = 'night_user' THEN pre_repeat END)  AS n_pre_r,
        MAX(CASE WHEN cohort = 'night_user' THEN post_repeat END) AS n_post_r,
        MAX(CASE WHEN cohort = 'day_only' THEN pre_repeat END)    AS d_pre_r,
        MAX(CASE WHEN cohort = 'day_only' THEN post_repeat END)   AS d_post_r
    FROM m
)
SELECT 'day_orders_per_customer' AS metric,
       n_pre_o - d_pre_o AS pre_diff_night_minus_day_only,
       n_post_o - d_post_o AS post_diff_night_minus_day_only,
       n_post_o - n_pre_o AS change_night_user,
       d_post_o - d_pre_o AS change_day_only,
       (n_post_o - n_pre_o) - (d_post_o - d_pre_o) AS diff_in_diff FROM p
UNION ALL
SELECT 'day_gmv_per_customer',
       n_pre_g - d_pre_g, n_post_g - d_post_g,
       n_post_g - n_pre_g, d_post_g - d_pre_g,
       (n_post_g - n_pre_g) - (d_post_g - d_pre_g) FROM p
UNION ALL
SELECT 'aov',
       n_pre_a - d_pre_a, n_post_a - d_post_a,
       n_post_a - n_pre_a, d_post_a - d_pre_a,
       (n_post_a - n_pre_a) - (d_post_a - d_pre_a) FROM p
UNION ALL
SELECT 'day_contribution_per_customer',
       n_pre_c - d_pre_c, n_post_c - d_post_c,
       n_post_c - n_pre_c, d_post_c - d_pre_c,
       (n_post_c - n_pre_c) - (d_post_c - d_pre_c) FROM p
UNION ALL
SELECT 'repeat_rate',
       n_pre_r - d_pre_r, n_post_r - d_post_r,
       n_post_r - n_pre_r, d_post_r - d_pre_r,
       (n_post_r - n_pre_r) - (d_post_r - d_pre_r) FROM p;

-- @query reconciliation
SELECT
    (SELECT COUNT(*) FROM cb_cohorts) AS assigned_customers,
    (SELECT COUNT(*) FROM cb_cohorts WHERE cohort = 'night_user')
        AS night_users,
    (SELECT COUNT(*) FROM cb_cohorts WHERE cohort = 'day_only')
        AS day_only_customers,
    (SELECT COUNT(*) FROM cb_cohorts WHERE cohort = 'neither')
        AS neither_customers,
    (SELECT MIN(order_date) FROM order_contribution) AS first_delivered_date,
    (SELECT MAX(order_date) FROM order_contribution) AS last_delivered_date,
    (SELECT COUNT(DISTINCT order_date) FROM order_contribution
      WHERE order_date BETWEEN DATE '2026-08-03' AND DATE '2026-09-27')
        AS pre_window_days_with_orders,
    (SELECT COUNT(DISTINCT order_date) FROM order_contribution
      WHERE order_date BETWEEN DATE '2026-09-28' AND DATE '2026-11-22')
        AS post_window_days_with_orders,
    (SELECT COUNT(*) FROM order_contribution
      WHERE order_date < DATE '2026-08-03'
         OR order_date > DATE '2026-11-22') AS delivered_outside_windows,
    (SELECT COUNT(*) FROM order_contribution
      WHERE order_date < DATE '2026-09-28' AND is_night)
        AS pre_launch_night_orders,
    (SELECT COUNT(*) FROM order_contribution
      WHERE since_launch AND NOT is_night) AS post_day_orders,
    (SELECT COUNT(*) FROM order_contribution
      WHERE since_launch AND is_night) AS post_night_orders,
    (SELECT SUM(post_day_orders) FROM cb_customer_daytime)
        AS cohort_post_day_orders,
    (SELECT SUM(post_night_orders) FROM cb_customer_daytime)
        AS cohort_post_night_orders,
    (SELECT SUM(post_day_contribution) FROM cb_customer_daytime)
        AS cohort_post_day_contribution;
