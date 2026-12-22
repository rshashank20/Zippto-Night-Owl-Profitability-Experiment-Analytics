-- Zippto Night Owl: analytical data model (DuckDB dialect).
-- Run from the repo root so the relative paths resolve.
-- Definitions: night = 00:00 <= IST < 04:00; since launch >= 2026-09-28 00:00 IST.
-- Primary margin uses the exact cost-sheet formula. Refund adjustment is a
-- separate sensitivity column, never folded into the primary answer.

CREATE OR REPLACE VIEW clean_orders AS
SELECT * FROM read_parquet('data/processed/clean_orders.parquet');

CREATE OR REPLACE VIEW delivered_orders AS
SELECT * FROM clean_orders WHERE status = 'DELIVERED';

-- Refunds pre-aggregated to one row per original order: joining this can
-- never multiply delivered-order rows.
CREATE OR REPLACE VIEW refunds_by_original AS
SELECT
    original_order_id,
    COUNT(*)        AS refund_rows,
    SUM(gmv)        AS refund_gmv          -- negative
FROM clean_orders
WHERE status = 'REFUNDED'
GROUP BY original_order_id;

CREATE OR REPLACE VIEW experiment_assignments AS
SELECT customer_id, experiment_group
FROM read_csv_auto('data/raw/experiment_assignment.csv');

CREATE OR REPLACE VIEW rider_costs AS
SELECT hour, rider_cost_per_order
FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

CREATE OR REPLACE VIEW night_stores AS
SELECT store_id, city
FROM read_csv_auto('data/raw/stores.csv')
WHERE night_enabled;

-- Complete post-launch nights. Delivered data ends 2026-11-22 23:59 IST, so
-- the night of 2026-11-22 (00:00-04:00) is complete and 2026-11-23 is not
-- (only refund rows fall on 23 Nov). Calendar = 2026-09-28 .. 2026-11-22
-- inclusive = 56 nights. Derived from max delivered date, not hardcoded.
CREATE OR REPLACE VIEW calendar_nights AS
SELECT CAST(d AS DATE) AS night_date
FROM generate_series(
    DATE '2026-09-28',
    (SELECT CAST(MAX(created_at_ist) AS DATE) FROM delivered_orders),
    INTERVAL 1 DAY
) AS t(d);

-- Every night-enabled store x every calendar night, including zero-order
-- store-nights. Occupied store-nights allocate their Rs 2,300 across that
-- store-night's delivered night orders; zero-order store-nights keep their
-- cost unallocated here and it is added back in aggregate margins, so the
-- calendar total is counted exactly once.
CREATE OR REPLACE VIEW store_nights AS
WITH night_order_counts AS (
    SELECT CAST(created_at_ist AS DATE) AS night_date, store_id,
           COUNT(*) AS night_orders
    FROM delivered_orders
    WHERE since_launch AND is_night
    GROUP BY 1, 2
)
SELECT
    c.night_date,
    s.store_id,
    s.city,
    COALESCE(n.night_orders, 0)              AS night_orders,
    2300.0                                   AS store_night_cost,
    CASE WHEN COALESCE(n.night_orders, 0) > 0
         THEN 2300.0 / n.night_orders END    AS allocated_cost_per_order,
    CASE WHEN COALESCE(n.night_orders, 0) > 0
         THEN 2300.0 ELSE 0.0 END            AS allocated_cost,
    CASE WHEN COALESCE(n.night_orders, 0) = 0
         THEN 2300.0 ELSE 0.0 END            AS unallocated_cost
FROM calendar_nights c
CROSS JOIN night_stores s
LEFT JOIN night_order_counts n
  ON n.night_date = c.night_date AND n.store_id = s.store_id;

-- Primary analytical view: exactly one row per delivered order.
CREATE OR REPLACE VIEW order_contribution AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.city_clean AS city,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    o.hour_ist,
    o.is_night,
    o.since_launch,
    CASE WHEN o.is_night THEN 'night' ELSE 'day' END AS band,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS on_time,
    COALESCE(r.refund_gmv, 0.0)  AS refund_gmv,
    COALESCE(r.refund_rows, 0)   AS refund_rows,
    o.gmv + COALESCE(r.refund_gmv, 0.0) AS net_gmv,
    -- PRIMARY (exact cost sheet): 22% of (GMV - discount) + delivery fee
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    -- SENSITIVITY only: refunded GMV removed from the margin base;
    -- discount and delivery fee left as charged (refund rows carry 0/0).
    0.22 * (o.gmv + COALESCE(r.refund_gmv, 0.0) - o.discount)
        + o.delivery_fee AS net_revenue_refund_adj,
    rc.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS allocated_store_cost,
    0.22 * (o.gmv - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - 7.0
        - CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS contribution,
    0.22 * (o.gmv + COALESCE(r.refund_gmv, 0.0) - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - 7.0
        - CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS contribution_refund_adj,
    e.experiment_group
FROM delivered_orders o
LEFT JOIN refunds_by_original r ON r.original_order_id = o.order_id
JOIN rider_costs rc ON rc.hour = o.hour_ist
LEFT JOIN store_nights sn
  ON o.is_night AND o.since_launch
 AND sn.night_date = CAST(o.created_at_ist AS DATE)
 AND sn.store_id = o.store_id
LEFT JOIN experiment_assignments e ON e.customer_id = o.customer_id;
