# Zippto Night Owl - 12 business questions: answers

DuckDB SQL over the analytical views in `sql/01_analytical_views.sql`; queries in `sql/03_business_questions.sql`. Definitions: night = 00:00 <= IST < 04:00; since launch >= 2026-09-28 00:00 IST; cleaned delivered orders; refunds attributed to the original order. Full precision kept until presentation.

## Q1. How many delivered orders are there after cleaning (all 16 weeks)?

Definition: Cleaned DELIVERED rows, full period.

| delivered_orders_all_16_weeks |
|---|
| 316,981 |

```sql
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders;
```

## Q2. Net GMV (GMV minus refunds) by city since launch, ranked?

Definition: Gross GMV + linked refund GMV (negative), refunds attributed to the original order's city/launch period.

| city | gross_gmv | linked_refunds | net_gmv |
|---|---|---|---|
| Bengaluru | 32,768,928.70 | -645,156.96 | 32,123,771.74 |
| Mumbai | 29,750,190.00 | -586,162.51 | 29,164,027.49 |
| Gurugram | 17,351,666.92 | -334,294.26 | 17,017,372.66 |
| Hyderabad | 17,133,019.82 | -317,167.30 | 16,815,852.52 |

```sql
SELECT city,
       SUM(gmv) AS gross_gmv,
       SUM(refund_gmv) AS linked_refunds,
       SUM(net_gmv) AS net_gmv
FROM order_contribution
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;
```

## Q3. Share of orders since launch that are night orders (%)?

Definition: Delivered since launch; night = 00:00 <= IST < 04:00.

| orders_since_launch | night_orders | night_share_pct |
|---|---|---|
| 173,726 | 29,343 | 16.89 |

```sql
SELECT COUNT(*) AS orders_since_launch,
       SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
       100.0 * AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END) AS night_share_pct
FROM order_contribution
WHERE since_launch;
```

## Q4. Average order value (GMV), night vs day, since launch?

Definition: Gross GMV per delivered order (refunds not netted).

| band | orders | aov_gmv |
|---|---|---|
| night | 29,343 | 475.08 |
| day | 144,383 | 575.30 |

```sql
SELECT band, COUNT(*) AS orders, AVG(gmv) AS aov_gmv
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;
```

## Q5. On-time % night vs day since launch?

Definition: delivered_minutes <= promised_minutes.

| band | orders | on_time_pct |
|---|---|---|
| night | 29,343 | 80.31 |
| day | 144,383 | 66.58 |

```sql
SELECT band, COUNT(*) AS orders,
       100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;
```

## Q6. Contribution margin per order, night vs day, since launch?

Definition: Net revenue 0.22*(GMV-discount)+delivery fee, minus hourly rider cost, Rs 7 packaging, and night store cost Rs 2,300/store-night over 56 nights x 16 night stores incl. zero-order store-nights.

| band | orders | contribution_per_order | contribution_total |
|---|---|---|---|
| night | 29,343 | -21.52 | -631,513.43 |
| day | 144,383 | 97.17 | 14,030,313.76 |

```sql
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
```

## Q7. City with most negative contribution margin per night order?

Definition: Same margin definition as Q6, night orders only, by city.

| city | night_orders | night_contribution_per_order |
|---|---|---|
| Hyderabad | 5,061 | -52.14 |
| Gurugram | 5,239 | -50.65 |
| Mumbai | 8,973 | -9.41 |
| Bengaluru | 10,070 | -1.77 |

```sql
SELECT city, COUNT(*) AS night_orders,
       (SUM(contribution)
        - (SELECT SUM(unallocated_cost) FROM store_nights sn
           WHERE sn.city = oc.city)) / COUNT(*) AS night_contribution_per_order
FROM order_contribution oc
WHERE since_launch AND is_night
GROUP BY city
ORDER BY night_contribution_per_order ASC;
```

## Q8. Night repeat rate since launch?

Definition: Of distinct customers with >=1 night order, % with >=2.

| customers_with_night_order | repeat_customers | night_repeat_rate_pct |
|---|---|---|
| 8,968 | 7,687 | 85.72 |

```sql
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
```

## Q9. Refund rate night vs day since launch?

Definition: Refunded GMV (attributed to original order's band) / gross GMV.

| band | gross_gmv | refunded_gmv | refund_rate_pct |
|---|---|---|---|
| night | 13,940,154.26 | 378,998.28 | 2.72 |
| day | 83,063,651.18 | 1,503,782.75 | 1.81 |

```sql
SELECT band, SUM(gmv) AS gross_gmv, -SUM(refund_gmv) AS refunded_gmv,
       100.0 * (-SUM(refund_gmv)) / SUM(gmv) AS refund_rate_pct
FROM order_contribution
WHERE since_launch
GROUP BY band
ORDER BY band DESC;
```

## Q10. Duplicate order rows removed?

Definition: Computed from raw data/raw/orders.csv: raw rows minus distinct order_id (duplicate excess rows).

| duplicate_rows_removed | raw_rows | distinct_order_ids |
|---|---|---|
| 3,702 | 340,249 | 336,547 |

```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed,
       COUNT(*) AS raw_rows,
       COUNT(DISTINCT order_id) AS distinct_order_ids
FROM read_csv_auto('data/raw/orders.csv', header = true,
                   all_varchar = true);
```

## Q11. Raw rows with UTC timestamps?

Definition: Computed from raw data/raw/orders.csv: created_at values with a Z (UTC) suffix.

| raw_utc_timestamp_rows |
|---|
| 102,224 |

```sql
SELECT COUNT(*) AS raw_utc_timestamp_rows
FROM read_csv_auto('data/raw/orders.csv', header = true,
                   all_varchar = true)
WHERE created_at LIKE '%Z';
```

## Q12. Experiment: night orders per assigned user by group + % lift?

Definition: ITT: every assigned user in denominator incl. zero night orders; lift = free_delivery/control - 1.

| experiment_group | assigned_users | night_orders | night_orders_per_assigned_user | lift_vs_control_pct |
|---|---|---|---|---|
| free_delivery | 21,098 | 15,754 | 0.7467 | 14.85 |
| control | 20,902 | 13,589 | 0.6501 | 0.00 |

```sql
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
```
