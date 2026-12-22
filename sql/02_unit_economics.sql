-- Unit economics (DuckDB). Requires sql/01_analytical_views.sql first.
-- Aggregate night margin includes unallocated zero-order store-night cost:
--   (SUM(order contribution) - SUM(unallocated store cost)) / night orders
-- so allocated + unallocated always reconciles to the calendar total.

-- @query reconciliation
SELECT
    (SELECT COUNT(*) FROM delivered_orders)            AS delivered_rows,
    (SELECT COUNT(*) FROM order_contribution)          AS contribution_rows,
    (SELECT COUNT(DISTINCT order_id) FROM order_contribution) AS distinct_orders,
    (SELECT COUNT(*) FROM store_nights)                AS store_nights,
    (SELECT COUNT(*) FROM store_nights WHERE night_orders = 0) AS zero_order_store_nights,
    (SELECT SUM(store_night_cost) FROM store_nights)   AS calendar_store_cost,
    (SELECT SUM(allocated_cost) FROM store_nights)     AS allocated_store_cost,
    (SELECT SUM(unallocated_cost) FROM store_nights)   AS unallocated_store_cost,
    (SELECT SUM(allocated_store_cost) FROM order_contribution
      WHERE since_launch AND is_night)                 AS allocated_on_orders;

-- @query night_vs_day
SELECT
    band,
    COUNT(*) AS orders,
    AVG(gmv) AS aov_gmv,
    AVG(discount) AS avg_discount,
    AVG(delivery_fee) AS avg_delivery_fee,
    AVG(net_revenue) AS avg_net_revenue,
    AVG(rider_cost) AS avg_rider_cost,
    AVG(packaging_cost) AS avg_packaging_cost,
    AVG(allocated_store_cost) AS avg_allocated_store_cost,
    SUM(contribution) AS contribution_total_allocated_basis,
    CASE WHEN band = 'night'
         THEN (SUM(contribution)
               - (SELECT SUM(unallocated_cost) FROM store_nights)) / COUNT(*)
         ELSE SUM(contribution) / COUNT(*) END AS contribution_per_order,
    CASE WHEN band = 'night'
         THEN (SUM(contribution_refund_adj)
               - (SELECT SUM(unallocated_cost) FROM store_nights)) / COUNT(*)
         ELSE SUM(contribution_refund_adj) / COUNT(*) END
        AS contribution_per_order_refund_adj
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query by_city
SELECT
    city, band,
    COUNT(*) AS orders,
    AVG(gmv) AS aov_gmv,
    AVG(net_revenue) AS avg_net_revenue,
    AVG(rider_cost) AS avg_rider_cost,
    AVG(allocated_store_cost) AS avg_allocated_store_cost,
    CASE WHEN band = 'night'
         THEN (SUM(contribution)
               - (SELECT SUM(unallocated_cost) FROM store_nights sn
                  WHERE sn.city = oc.city)) / COUNT(*)
         ELSE SUM(contribution) / COUNT(*) END AS contribution_per_order,
    SUM(contribution) AS contribution_total_allocated_basis
FROM order_contribution oc
WHERE since_launch
GROUP BY city, band
ORDER BY city, band DESC;

-- @query hourly
SELECT
    hour_ist, band,
    COUNT(*) AS orders,
    AVG(gmv) AS aov_gmv,
    AVG(delivery_fee) AS avg_delivery_fee,
    AVG(net_revenue) AS avg_net_revenue,
    AVG(rider_cost) AS rider_cost,
    AVG(contribution) AS contribution_per_order_allocated_basis
FROM order_contribution
WHERE since_launch
GROUP BY hour_ist, band
ORDER BY hour_ist;

-- @query waterfall_night_vs_day
SELECT
    band,
    AVG(0.22 * gmv) AS goods_margin_on_gmv,
    AVG(-0.22 * discount) AS discount_drag,
    AVG(delivery_fee) AS delivery_fee,
    AVG(-rider_cost) AS rider,
    AVG(-packaging_cost) AS packaging,
    AVG(-allocated_store_cost) AS allocated_store,
    CASE WHEN band = 'night'
         THEN -(SELECT SUM(unallocated_cost) FROM store_nights) / COUNT(*)
         ELSE 0.0 END AS unallocated_store_per_order,
    CASE WHEN band = 'night'
         THEN (SUM(contribution)
               - (SELECT SUM(unallocated_cost) FROM store_nights)) / COUNT(*)
         ELSE SUM(contribution) / COUNT(*) END AS contribution_per_order
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;

-- @query break_even
WITH night AS (
    SELECT city, COUNT(*) AS orders,
           SUM(net_revenue - rider_cost - packaging_cost) AS pre_store_total,
           AVG(net_revenue - rider_cost - packaging_cost) AS pre_store_per_order
    FROM order_contribution WHERE since_launch AND is_night GROUP BY city
),
all_night AS (
    SELECT 'ALL' AS city, COUNT(*) AS orders,
           SUM(net_revenue - rider_cost - packaging_cost) AS pre_store_total,
           AVG(net_revenue - rider_cost - packaging_cost) AS pre_store_per_order
    FROM order_contribution WHERE since_launch AND is_night
)
SELECT city, orders, pre_store_per_order,
       2300.0 / pre_store_per_order AS break_even_orders_per_store_night,
       orders / (56.0 * 4) AS actual_orders_per_store_night_city_basis
FROM night
UNION ALL
SELECT city, orders, pre_store_per_order,
       2300.0 / pre_store_per_order,
       orders / (56.0 * 16)
FROM all_night
ORDER BY city;

-- @query fixed_vs_variable
SELECT
    SUM(net_revenue) AS night_net_revenue,
    SUM(rider_cost) AS night_rider_variable,
    SUM(packaging_cost) AS night_packaging_variable,
    (SELECT SUM(store_night_cost) FROM store_nights) AS night_store_fixed,
    SUM(net_revenue - rider_cost - packaging_cost) AS pre_store_contribution,
    SUM(net_revenue - rider_cost - packaging_cost)
        - (SELECT SUM(store_night_cost) FROM store_nights) AS night_contribution_total
FROM order_contribution
WHERE since_launch AND is_night;

-- @query store_night_distribution
SELECT city,
       COUNT(*) AS store_nights,
       SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order,
       MIN(night_orders) AS min_orders,
       AVG(night_orders) AS avg_orders,
       MAX(night_orders) AS max_orders,
       SUM(store_night_cost) AS store_cost_total
FROM store_nights
GROUP BY city
ORDER BY city;
