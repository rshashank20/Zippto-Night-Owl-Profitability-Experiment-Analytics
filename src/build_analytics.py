"""Module 2/3 - Zippto Night Owl: unit economics + 12 business questions.

Builds the DuckDB analytical model (sql/01_analytical_views.sql), runs
sql/02_unit_economics.sql and sql/03_business_questions.sql, and writes:

- reports/unit_economics_counts.json   headline margin numbers
- reports/business_answers.json        machine-readable 12 answers
- reports/business_answers.md          answer table with exact SQL
- dashboard/data/orders_since_launch.csv.gz  full order-level extract
- dashboard/data/orders_since_launch_part*.csv  compact coded extract the
  deployed dashboard reads (split so each part stays small enough to push;
  categoricals coded, date as days since 2026-09-28, money rounded to 2dp;
  customer_id retained so distinct-customer metrics recalculate per filter)

Primary margin = exact cost-sheet formula. Refund adjustment is reported
only as a sensitivity. Run from repo root:  python src/build_analytics.py
"""

import json
import re
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS = {
    "Q1": ("How many delivered orders are there after cleaning (all 16 weeks)?",
           "Cleaned DELIVERED rows, full period."),
    "Q2": ("Net GMV (GMV minus refunds) by city since launch, ranked?",
           "Gross GMV + linked refund GMV (negative), refunds attributed to "
           "the original order's city/launch period."),
    "Q3": ("Share of orders since launch that are night orders (%)?",
           "Delivered since launch; night = 00:00 <= IST < 04:00."),
    "Q4": ("Average order value (GMV), night vs day, since launch?",
           "Gross GMV per delivered order (refunds not netted)."),
    "Q5": ("On-time % night vs day since launch?",
           "delivered_minutes <= promised_minutes."),
    "Q6": ("Contribution margin per order, night vs day, since launch?",
           "Net revenue 0.22*(GMV-discount)+delivery fee, minus hourly rider "
           "cost, Rs 7 packaging, and night store cost Rs 2,300/store-night "
           "over 56 nights x 16 night stores incl. zero-order store-nights."),
    "Q7": ("City with most negative contribution margin per night order?",
           "Same margin definition as Q6, night orders only, by city."),
    "Q8": ("Night repeat rate since launch?",
           "Of distinct customers with >=1 night order, % with >=2."),
    "Q9": ("Refund rate night vs day since launch?",
           "Refunded GMV (attributed to original order's band) / gross GMV."),
    "Q10": ("Duplicate order rows removed?",
            "Computed from raw data/raw/orders.csv: raw rows minus "
            "distinct order_id (duplicate excess rows)."),
    "Q11": ("Raw rows with UTC timestamps?",
            "Computed from raw data/raw/orders.csv: created_at values "
            "with a Z (UTC) suffix."),
    "Q12": ("Experiment: night orders per assigned user by group + % lift?",
            "ITT: every assigned user in denominator incl. zero night orders; "
            "lift = free_delivery/control - 1."),
}


def connect():
    con = duckdb.connect()
    con.execute(f"SET file_search_path='{ROOT}'")
    # Views use repo-relative paths; run with repo root as working dir.
    import os
    os.chdir(ROOT)
    con.execute((ROOT / "sql/01_analytical_views.sql").read_text())
    return con


def parse_queries(path):
    """Split a .sql file into {name: sql} on '-- @query NAME' markers."""
    text = Path(path).read_text()
    parts = re.split(r"-- @query (\w+)\n", text)
    queries = {}
    for i in range(1, len(parts), 2):
        sql = parts[i + 1].strip()
        # drop trailing comments of next section already handled by split
        queries[parts[i]] = sql.rstrip(";").strip()
    return queries


def run_queries(con, path):
    out = {}
    for name, sql in parse_queries(path).items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        out[name] = {"sql": sql, "rows": rows}
    return out


def fmt(v, column=None):
    if isinstance(v, float):
        # Q12 rates are small; 2dp would hide the lift's basis.
        if column == "night_orders_per_assigned_user":
            return f"{v:,.4f}"
        return f"{v:,.2f}"
    return f"{v:,}" if isinstance(v, int) else str(v)


def main():
    con = connect()
    ue = run_queries(con, ROOT / "sql/02_unit_economics.sql")
    bq = run_queries(con, ROOT / "sql/03_business_questions.sql")

    counts = {k: v["rows"] for k, v in ue.items()}
    (ROOT / "reports/unit_economics_counts.json").write_text(
        json.dumps(counts, indent=2, default=str))
    answers = {k: v["rows"] for k, v in bq.items()}
    (ROOT / "reports/business_answers.json").write_text(
        json.dumps(answers, indent=2, default=str))

    # Answer table markdown with exact SQL.
    lines = ["# Zippto Night Owl - 12 business questions: answers",
             "",
             "DuckDB SQL over the analytical views in "
             "`sql/01_analytical_views.sql`; queries in "
             "`sql/03_business_questions.sql`. Definitions: night = "
             "00:00 <= IST < 04:00; since launch >= 2026-09-28 00:00 IST; "
             "cleaned delivered orders; refunds attributed to the original "
             "order. Full precision kept until presentation.",
             ""]
    for qid, (question, definition) in QUESTIONS.items():
        lines += [f"## {qid}. {question}", "", f"Definition: {definition}", ""]
        rows = bq[qid]["rows"]
        if rows:
            cols = list(rows[0])
            lines.append("| " + " | ".join(cols) + " |")
            lines.append("|" + "---|" * len(cols))
            for r in rows:
                lines.append("| " + " | ".join(fmt(r[c], c) for c in cols) + " |")
            lines.append("")
        lines += ["```sql", bq[qid]["sql"] + ";", "```", ""]
    (ROOT / "reports/business_answers.md").write_text("\n".join(lines))

    # Dashboard extract: order-level, since launch.
    extract = ROOT / "dashboard/data/orders_since_launch.csv.gz"
    extract.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT order_id, customer_id, city, order_date, hour_ist, band,
                   CAST(date_trunc('week', order_date) AS DATE) AS week_start,
                   experiment_group, gmv, net_gmv, discount, delivery_fee,
                   net_revenue, rider_cost, packaging_cost,
                   allocated_store_cost, contribution, on_time
            FROM order_contribution WHERE since_launch
            ORDER BY created_at_ist
        ) TO '{extract}' (HEADER, COMPRESSION gzip)
    """)
    # Compact coded extract for the deployed dashboard, split into parts.
    # Codes: city 0 Bengaluru 1 Gurugram 2 Hyderabad 3 Mumbai;
    # band 1 night 0 day; experiment_group 1 free_delivery 0 control.
    # date_offset = days since launch (2026-09-28); week and day-of-week
    # are derived in the app. contribution = net_revenue - rider_cost
    # - 7 packaging - allocated_store_cost (derived in the app).
    import glob
    import os as _os
    for stale in glob.glob(str(ROOT / "dashboard/data/orders_since_launch_part*.csv")):
        _os.remove(stale)
    compact = con.execute("""
        SELECT CAST(substr(customer_id, 2) AS INTEGER) AS customer_id,
               CASE city WHEN 'Bengaluru' THEN 0 WHEN 'Gurugram' THEN 1
                         WHEN 'Hyderabad' THEN 2 ELSE 3 END AS city,
               CAST(order_date - DATE '2026-09-28' AS INTEGER) AS date_offset,
               hour_ist,
               CASE WHEN band = 'night' THEN 1 ELSE 0 END AS band,
               CASE WHEN experiment_group = 'free_delivery'
                    THEN 1 ELSE 0 END AS experiment_group,
               ROUND(gmv, 2) AS gmv,
               ROUND(discount, 2) AS discount,
               ROUND(delivery_fee, 2) AS delivery_fee,
               ROUND(net_revenue, 2) AS net_revenue,
               CAST(rider_cost AS INTEGER) AS rider_cost,
               ROUND(allocated_store_cost, 2) AS allocated_store_cost,
               ROUND(refund_gmv, 2) AS refund_gmv,
               CASE WHEN on_time THEN 1 ELSE 0 END AS on_time,
               store_id
        FROM order_contribution WHERE since_launch
        ORDER BY created_at_ist
    """).fetchdf()
    n_parts = 6
    for i in range(n_parts):
        part = compact.iloc[i::n_parts]
        part.to_csv(
            ROOT / f"dashboard/data/orders_since_launch_part{i + 1}.csv",
            index=False)
    n = con.execute(
        "SELECT COUNT(*) FROM order_contribution WHERE since_launch"
    ).fetchone()[0]
    print(f"unit economics + 12 questions done; dashboard extract rows={n} "
          f"-> {extract} ({extract.stat().st_size/1e6:.2f} MB)")
    for row in ue["night_vs_day"]["rows"]:
        print(row["band"], "orders", row["orders"],
              "contribution/order", round(row["contribution_per_order"], 2))
    return ue, bq


if __name__ == "__main__":
    main()
