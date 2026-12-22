-- The 12 business questions (DuckDB). Requires sql/01_analytical_views.sql.
-- Q10/Q11 are computed directly from the raw competition file at
-- data/raw/orders.csv (gitignored; place the dataset there to reproduce,
-- run from repo root). No hardcoded audit literals.

-- @query Q1
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders;

-- @query Q2
SELECT city,
       SUM(gmv) AS gross_gmv,
       SUM(refund_gmv) AS linked_refunds,
       SUM(net_gmv) AS net_gmv
FROM order_contribution
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- @query Q3
SELECT COUNT(*) AS orders_since_launch,
       SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
       100.0 * AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END) AS night_share_pct
FROM order_contribution
WHERE since_launch;

-- @query Q4
SELECT band, COUNT(*) AS orders, AVG(gmv) AS aov_gmv
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query Q5
SELECT band, COUNT(*) AS orders,
       100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query Q6
SELECT band, COUNT(*) AS orders,
       CASE WHEN band = 'night'
            THEN (SUM(contribution)
                  - (SELECT SUM(unallocated_cost) FROM store_nights)) / COUNT(*)
            ELSE SUM(contribution) / COUNT(*) END AS contribution_per_order,
       CASE WHEN band = 'night'
            THEN SUM(contribution)
                 - (SELECT SUM(unallocated_cost) FROM store_nights)
            ELSE SUM(contribution) END AS contribution_total
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query Q7
SELECT city, COUNT(*) AS night_orders,
       (SUM(contribution)
        - (SELECT SUM(unallocated_cost) FROM store_nights sn
           WHERE sn.city = oc.city)) / COUNT(*) AS night_contribution_per_order
FROM order_contribution oc
WHERE since_launch AND is_night
GROUP BY city
ORDER BY night_contribution_per_order ASC;

-- @query Q8
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM order_contribution
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT COUNT(*) AS customers_with_night_order,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END)
           AS night_repeat_rate_pct
FROM per_customer;

-- @query Q9
SELECT band, SUM(gmv) AS gross_gmv, -SUM(refund_gmv) AS refunded_gmv,
       100.0 * (-SUM(refund_gmv)) / SUM(gmv) AS refund_rate_pct
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query Q10
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed,
       COUNT(*) AS raw_rows,
       COUNT(DISTINCT order_id) AS distinct_order_ids
FROM read_csv_auto('data/raw/orders.csv', header = true,
                   all_varchar = true);

-- @query Q11
SELECT COUNT(*) AS raw_utc_timestamp_rows
FROM read_csv_auto('data/raw/orders.csv', header = true,
                   all_varchar = true)
WHERE created_at LIKE '%Z';

-- @query Q12
WITH night_per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM order_contribution
    WHERE since_launch AND is_night
    GROUP BY customer_id
),
per_assigned_user AS (
    SELECT e.experiment_group, e.customer_id,
           COALESCE(n.night_orders, 0) AS night_orders
    FROM experiment_assignments e
    LEFT JOIN night_per_customer n ON n.customer_id = e.customer_id
),
group_means AS (
    SELECT experiment_group,
           COUNT(*) AS assigned_users,
           SUM(night_orders) AS night_orders,
           AVG(night_orders) AS night_orders_per_assigned_user
    FROM per_assigned_user
    GROUP BY experiment_group
)
SELECT *,
       100.0 * (night_orders_per_assigned_user
                / (SELECT night_orders_per_assigned_user FROM group_means
                   WHERE experiment_group = 'control') - 1.0) AS lift_vs_control_pct
FROM group_means
ORDER BY experiment_group DESC;
