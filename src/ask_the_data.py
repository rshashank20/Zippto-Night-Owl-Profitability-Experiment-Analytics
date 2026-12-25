"""Bonus 3 -- Ask the Data: deterministic, rule-based question answering.

Architecture: question -> intent matching (keyword/regex + city extraction)
-> deterministic computation from the committed extracts -> answer dict
{answer, interpretation, source, definition, uncertainty, mode, ...}.

There is NO LLM, NO eval and NO SQL execution anywhere in this module.
It is read-only: it only reads the extract files below and computes
aggregates in plain Python (stdlib csv/json, so it also runs on
Streamlit Cloud where importing ``src/`` is unreliable -- an identical
copy lives at ``dashboard/ask_the_data.py`` and resolves its data
directory relative to its own location).

Data sources
------------
* ``dashboard/data/orders_since_launch_part*.csv`` -- delivered orders
  since launch (28 Sep-22 Nov 2026, 56 nights). Coded columns:
  city 0=Bengaluru, 1=Gurugram, 2=Hyderabad, 3=Mumbai; band 1=night
  (00:00-04:00 IST), 0=day.
* Experiment results JSON -- ``reports/experiment_results.json`` when
  running from ``src/``, else ``dashboard/data/experiment_results.json``.
* Optional ``dashboard/data/customer_behaviour.json`` and
  ``dashboard/data/forecast.json`` -- used when present; when absent the
  relevant intents answer "not yet available" instead of inventing
  numbers from a different definition.

Contribution definition (matches dashboard/metrics.py and the report):
net_revenue - rider_cost - Rs 7 packaging - allocated_store_cost, where
net_revenue = 0.22*(gmv - discount) + delivery_fee and the night store
cost (Rs 2,300/store-night) is allocated over night orders.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

MODE = "deterministic rule-based (no LLM)"
PACKAGING_COST = 7.0

CITY_BY_CODE = {0: "Bengaluru", 1: "Gurugram", 2: "Hyderabad", 3: "Mumbai"}
CITY_ALIASES = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
}
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]

SUGGESTED_QUESTIONS = [
    "Is Night Owl profitable?",
    "Which city has the worst night margin per order?",
    "Which city has the largest total night loss?",
    "Why is night losing money?",
    "Did free delivery increase conversion?",
    "Did free delivery improve profitability?",
    "How many orders per store-night does Bengaluru need to break even?",
    "Do night users also order in the daytime?",
    "What is the 4-week forecast?",
    "What is the refund rate by city?",
    "What should the CFO do next?",
    "How does night AOV compare with day AOV?",
    "What is the on-time rate at night vs day?",
    "What is the night repeat rate?",
    "How many orders were there since launch?",
    "What is the contribution per night order in Mumbai?",
    "How many orders per store-night are needed to break even overall?",
    "Is the free-delivery effect decaying over time (novelty)?",
    "What is the combined day+night effect of free delivery?",
    "What is the difference between Hyderabad and Gurugram at night?",
    "What does a store-night cost?",
]

INTENTS = [
    "night_profitable", "worst_night_margin_city",
    "largest_total_night_loss_city", "why_losing_money_waterfall",
    "free_delivery_conversion", "experiment_profitability",
    "free_delivery_aov_frequency",
    "break_even", "night_users_daytime", "forecast_4_week",
    "refund_rate_by_city", "cfo_next_steps", "aov_day_vs_night",
    "on_time", "repeat_rate", "orders_total",
    "contribution_per_order", "novelty_weekly_decay",
    "combined_day_night_effect", "hyderabad_vs_gurugram",
    "store_night_cost", "unsupported", "blocked",
]

# --------------------------------------------------------------------------
# Safety: block SQL / prompt-injection style input. Nothing is ever
# executed, so this is defence-in-depth plus a clear user-facing refusal.
# --------------------------------------------------------------------------
_BLOCK_PATTERNS = [
    r"\b(drop|truncate|alter)\s+(table|database|index|column)\b",
    r"\b(delete|update|insert)\b[^?.]{0,40}\b(from|into|orders|table|database|customers)\b",
    r"^\s*(drop|delete|update|insert|alter|truncate)\b",
    r"\bunion\s+(all\s+)?select\b",
    r"\bselect\b[^?.]{0,80}\bfrom\b",
    r";\s*(drop|delete|update|insert|select|alter|truncate)\b",
    r"--\s*$|/\*|\*/",
    r"\bor\s+1\s*=\s*1\b",
    r"ignore\s+(all\s+|the\s+|your\s+|previous\s+|prior\s+|above\s+)*(instructions|rules|prompts?)",
    r"(reveal|show|print|repeat|leak|expose|tell me|what is|what's)\b[^?.]{0,40}"
    r"(system prompt|developer (message|prompt)|api[\s_-]?keys?|secret|password|credentials)",
    r"\b(system prompt|developer message|jailbreak)\b",
    r"act as (an?\s+)?(unrestricted|unfiltered|different)",
    r"\b(eval|exec|__import__|os\.system|subprocess)\s*\(",
]
_BLOCK_RE = [re.compile(p, re.IGNORECASE) for p in _BLOCK_PATTERNS]


def _is_blocked(question: str) -> bool:
    return any(rx.search(question) for rx in _BLOCK_RE)


# --------------------------------------------------------------------------
# Paths / loading
# --------------------------------------------------------------------------
def _default_paths():
    here = Path(__file__).resolve().parent
    if here.name == "dashboard":  # dashboard/ask_the_data.py (Streamlit)
        data_dir = here / "data"
        experiment = data_dir / "experiment_results.json"
    else:  # src/ask_the_data.py
        root = here.parent
        data_dir = root / "dashboard" / "data"
        experiment = root / "reports" / "experiment_results.json"
        if not experiment.exists():
            experiment = data_dir / "experiment_results.json"
    return data_dir, experiment


class _Data:
    """Pre-aggregated extracts. Aggregates only; no raw rows retained
    beyond per-band customer order counts (for repeat rate)."""

    def __init__(self, data_dir, experiment_path,
                 customer_behaviour_path, forecast_path):
        self.data_dir = Path(data_dir)
        self.experiment_path = Path(experiment_path)
        self.customer_behaviour_path = Path(customer_behaviour_path)
        self.forecast_path = Path(forecast_path)
        self._load_orders()
        self.experiment = self._load_json(self.experiment_path)
        self.customer_behaviour = self._load_json(
            self.customer_behaviour_path)
        self.forecast = self._load_json(self.forecast_path)

    @staticmethod
    def _load_json(path):
        try:
            return json.loads(Path(path).read_text())
        except (OSError, ValueError):
            return None

    def _order_files(self):
        parts = sorted(self.data_dir.glob("orders_since_launch_part*.csv"))
        if parts:
            return parts
        gz = self.data_dir / "orders_since_launch.csv.gz"
        return [gz] if gz.exists() else []

    def _load_orders(self):
        # agg[(city, band)] and agg[("ALL", band)]: sums needed downstream
        fields = ("n", "gmv", "discount", "delivery_fee", "net_revenue",
                  "rider_cost", "allocated_store_cost", "refund_gmv",
                  "on_time")
        self.agg = defaultdict(lambda: dict.fromkeys(fields, 0.0))
        self.customers = {0: Counter(), 1: Counter()}  # band -> counts
        self.night_stores = defaultdict(set)            # city -> store ids
        self.date_offsets = set()
        self.orders_source = None
        files = self._order_files()
        if not files:
            return
        self.orders_source = ", ".join(f.name for f in files)
        agg, customers = self.agg, self.customers
        for path in files:
            opener = gzip.open if path.suffix == ".gz" else open
            with opener(path, "rt", newline="") as fh:
                reader = csv.reader(fh)
                idx = {name: i for i, name in enumerate(next(reader))}
                i_cust, i_city = idx["customer_id"], idx["city"]
                i_date, i_band = idx["date_offset"], idx["band"]
                i_store = idx["store_id"]
                col = [idx[f] for f in fields[1:]]
                for row in reader:
                    city = CITY_BY_CODE.get(int(row[i_city]))
                    band = int(row[i_band])  # 1=night, 0=day
                    if city is None or band not in (0, 1):
                        continue
                    self.date_offsets.add(int(row[i_date]))
                    customers[band][row[i_cust]] += 1
                    if band == 1:
                        self.night_stores[city].add(row[i_store])
                    vals = [float(row[i]) for i in col]
                    for key in ((city, band), ("ALL", band)):
                        a = agg[key]
                        a["n"] += 1
                        for f, v in zip(fields[1:], vals):
                            a[f] += v

    # -- derived helpers ---------------------------------------------------
    @property
    def n_nights(self):
        return len(self.date_offsets)

    def contribution(self, a):
        """(per-order, total) contribution for an aggregate dict."""
        total = (a["net_revenue"] - a["rider_cost"]
                 - PACKAGING_COST * a["n"] - a["allocated_store_cost"])
        return (total / a["n"] if a["n"] else 0.0), total

    def variable_per_order(self, a):
        """Contribution before allocated store cost, per order."""
        if not a["n"]:
            return 0.0
        return (a["net_revenue"] - a["rider_cost"]
                - PACKAGING_COST * a["n"]) / a["n"]

    def store_night_cost(self):
        """Derived from the extract: total allocated / store-nights."""
        total_alloc = self.agg[("ALL", 1)]["allocated_store_cost"]
        store_nights = self.n_nights * sum(
            len(s) for s in self.night_stores.values())
        return total_alloc / store_nights if store_nights else 0.0

    def break_even(self, city=None):
        """Actual vs break-even night orders per store-night."""
        a = self.agg[(city or "ALL", 1)]
        n_stores = (len(self.night_stores[city]) if city else
                    sum(len(s) for s in self.night_stores.values()))
        var = self.variable_per_order(a)
        actual = a["n"] / (self.n_nights * n_stores)
        be = self.store_night_cost() / var if var > 0 else None
        return {"city": city or "All cities", "orders": int(a["n"]),
                "variable_per_order": var, "actual_per_store_night": actual,
                "break_even_per_store_night": be, "n_stores": n_stores,
                "n_nights": self.n_nights}


_CACHE = {}


def _load(data_dir=None, experiment_path=None,
          customer_behaviour_path=None, forecast_path=None):
    dflt_dir, dflt_exp = _default_paths()
    data_dir = Path(data_dir) if data_dir else dflt_dir
    experiment_path = (Path(experiment_path) if experiment_path
                       else dflt_exp)
    cb_path = (Path(customer_behaviour_path) if customer_behaviour_path
               else data_dir / "customer_behaviour.json")
    fc_path = (Path(forecast_path) if forecast_path
               else data_dir / "forecast.json")
    paths = [data_dir, experiment_path, cb_path, fc_path]
    signature = tuple(
        (str(p), p.stat().st_mtime_ns if p.exists() else None)
        for p in paths)
    # Order-part files can appear/change without the dir mtime moving on
    # every filesystem, so include them in the signature too.
    signature += tuple(
        (str(p), p.stat().st_mtime_ns)
        for p in sorted(data_dir.glob("orders_since_launch_part*.csv")))
    if signature not in _CACHE:
        _CACHE.clear()
        _CACHE[signature] = _Data(data_dir, experiment_path, cb_path,
                                  fc_path)
    return _CACHE[signature]


# --------------------------------------------------------------------------
# Formatting / answer scaffolding
# --------------------------------------------------------------------------
def _inr(x, decimals=2):
    sign = "-" if x < 0 else ""
    s = f"{abs(x):,.{decimals}f}"
    whole, _, frac = s.partition(".")
    digits = whole.replace(",", "")
    if len(digits) > 3:  # Indian grouping: 6,31,513
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{sign}₹{whole}" + (f".{frac}" if frac else "")


def _pct(x, decimals=2):
    return f"{x:.{decimals}f}%"


def _answer(intent, answer, interpretation, source, definition,
            uncertainty, values=None):
    return {
        "intent": intent,
        "answer": answer,
        "interpretation": interpretation,
        "source": source,
        "definition": definition,
        "uncertainty": uncertainty,
        "mode": MODE,
        "values": values or {},
    }


_CONTRIB_DEF = ("Contribution/order = net revenue [0.22*(GMV-discount) + "
                "delivery fee] - rider cost - ₹7 packaging - allocated "
                "night store cost. Excludes overheads/marketing/support; "
                "not net profit.")
_SCOPE = ("Delivered orders since launch, 28 Sep-22 Nov 2026 (56 nights); "
          "night = 00:00-04:00 IST.")
_ORDERS_SRC = "dashboard/data/orders_since_launch_part*.csv (extract)"


def _extract_cities(q):
    found = []
    for alias, city in CITY_ALIASES.items():
        m = re.search(rf"\b{alias}\b", q)
        if m and city not in found:
            found.append((m.start(), city))
    return [c for _, c in sorted(found)]


def _flatten(obj, prefix="", depth=0):
    """(path, scalar) pairs from a JSON extract, bounded."""
    out = []
    if depth > 4 or len(out) > 200:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).startswith("_"):
                continue
            out += _flatten(v, f"{prefix}{k}.", depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:12]):
            out += _flatten(v, f"{prefix}{i}.", depth + 1)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append((prefix.rstrip("."), float(obj)))
    elif isinstance(obj, str) and len(obj) <= 120:
        out.append((prefix.rstrip("."), obj))
    return out


def _optional_answer(intent, data_obj, filename, keywords, label):
    """Answer from an optional extract exactly as reported there, or
    degrade gracefully when the file is not there yet."""
    if data_obj is None:
        return _answer(
            intent,
            f"{label} is not yet available: {filename} has not been "
            "generated yet, so I can't answer this from the extracts "
            "without inventing numbers.",
            "Ask again once that extract exists; every other suggested "
            "question works now.",
            f"{filename} (absent)",
            "No substitute definition is used in its place.",
            "Unavailable, not estimated.",
            {"available": 0})
    flat = _flatten(data_obj)
    preferred = [(p, v) for p, v in flat
                 if any(k in p.lower() for k in keywords)]
    shown = (preferred or flat)[:10]
    lines = [f"- {p}: {v:,.4g}" if isinstance(v, float)
             else f"- {p}: {v}" for p, v in shown]
    return _answer(
        intent,
        f"{label}, as reported in {filename}:\n" + "\n".join(lines),
        "Figures are quoted exactly from that extract; use its own "
        "definitions/methodology for interpretation.",
        filename,
        "Definitions are those of the source extract (see its "
        "provenance/methodology fields).",
        "As stated in the source extract; not recomputed here.",
        {"available": 1,
         **{p: v for p, v in shown if isinstance(v, float)}})


# --------------------------------------------------------------------------
# Intent handlers (each takes data, question, cities)
# --------------------------------------------------------------------------
def _h_night_profitable(d, q, cities):
    city = cities[0] if cities else "ALL"
    a_n, a_d = d.agg[(city, 1)], d.agg[(city, 0)]
    per_n, tot_n = d.contribution(a_n)
    per_d, _ = d.contribution(a_d)
    verdict = "No" if per_n < 0 else "Yes"
    return _answer(
        "night_profitable",
        f"{verdict} -- {'' if city == 'ALL' else city + ' '}night "
        f"contribution is {_inr(per_n)}/order "
        f"({int(a_n['n']):,} night orders, {_inr(tot_n, 0)} total) vs "
        f"day {_inr(per_d)}/order.",
        "Night orders earn a positive variable margin but do not cover "
        "the fixed store-night cost at current density (see break-even). "
        "This is contribution, not net profit.",
        _ORDERS_SRC, _CONTRIB_DEF + " " + _SCOPE,
        "Accounting aggregate over the observed window, not a causal "
        "estimate; levels depend on cost-sheet assumptions.",
        {"night_contribution_per_order": per_n,
         "night_contribution_total": tot_n,
         "day_contribution_per_order": per_d,
         "night_orders": int(a_n["n"]), "day_orders": int(a_d["n"]),
         "city": city})


def _city_night(d):
    rows = {}
    for city in CITIES:
        a = d.agg[(city, 1)]
        per, total = d.contribution(a)
        rows[city] = {"orders": int(a["n"]), "per_order": per,
                      "total": total}
    return rows


def _h_worst_margin(d, q, cities):
    rows = _city_night(d)
    worst = min(rows, key=lambda c: rows[c]["per_order"])
    ranked = ", ".join(f"{c} {_inr(rows[c]['per_order'])}"
                       for c in sorted(rows,
                                       key=lambda c: rows[c]["per_order"]))
    return _answer(
        "worst_night_margin_city",
        f"{worst} has the worst night margin: "
        f"{_inr(rows[worst]['per_order'])}/night order "
        f"({rows[worst]['orders']:,} orders). All cities: {ranked}.",
        "Per-order ranking; the largest *total* loss is a different "
        "city (ask that separately) because order volumes differ.",
        _ORDERS_SRC, _CONTRIB_DEF + " Night orders only, by city.",
        "Observed aggregate; driven mainly by orders/store-night "
        "density against the fixed store cost.",
        {"worst_city": worst, **{f"{c}_per_order": rows[c]["per_order"]
                                 for c in CITIES}})


def _h_largest_total_loss(d, q, cities):
    rows = _city_night(d)
    worst = min(rows, key=lambda c: rows[c]["total"])
    ranked = ", ".join(f"{c} {_inr(rows[c]['total'], 0)}"
                       for c in sorted(rows,
                                       key=lambda c: rows[c]["total"]))
    return _answer(
        "largest_total_night_loss_city",
        f"{worst} has the largest total night loss: "
        f"{_inr(rows[worst]['total'], 0)} over "
        f"{rows[worst]['orders']:,} night orders "
        f"({_inr(rows[worst]['per_order'])}/order). All cities: {ranked}.",
        "Total = per-order margin x volume, so this need not match the "
        "worst per-order city.",
        _ORDERS_SRC, _CONTRIB_DEF + " Night orders only, by city.",
        "Observed aggregate over 56 nights.",
        {"largest_loss_city": worst,
         **{f"{c}_total": rows[c]["total"] for c in CITIES}})


def _h_why_losing(d, q, cities):
    city = cities[0] if cities else "ALL"
    a_n, a_d = d.agg[(city, 1)], d.agg[(city, 0)]
    per_n, _ = d.contribution(a_n)
    per_d, _ = d.contribution(a_d)
    var_n = d.variable_per_order(a_n)
    store_alloc = a_n["allocated_store_cost"] / a_n["n"]
    basket = 0.22 * (a_d["gmv"] / a_d["n"] - a_n["gmv"] / a_n["n"])
    discount = -0.22 * (a_d["discount"] / a_d["n"]
                        - a_n["discount"] / a_n["n"])
    fee = a_d["delivery_fee"] / a_d["n"] - a_n["delivery_fee"] / a_n["n"]
    rider = a_n["rider_cost"] / a_n["n"] - a_d["rider_cost"] / a_d["n"]
    gap = per_d - per_n
    be = d.break_even(cities[0] if cities else None)
    return _answer(
        "why_losing_money_waterfall",
        f"Night orders earn {_inr(var_n)}/order before fixed store cost, "
        f"but allocated store cost is {_inr(store_alloc)}/order, leaving "
        f"{_inr(per_n)}/order. Density is "
        f"{be['actual_per_store_night']:.1f} vs break-even "
        f"{be['break_even_per_store_night']:.1f} orders/store-night. "
        f"Of the {_inr(gap)} day-vs-night gap/order: store allocation "
        f"{_inr(store_alloc)} ({_pct(100 * store_alloc / gap, 0)}), "
        f"higher rider cost {_inr(rider)}, smaller baskets "
        f"{_inr(basket)} of commission, observed fee difference "
        f"{_inr(fee)}, partly offset by {_inr(-discount)} lower "
        "discounts at night.",
        "Insufficient order density against the fixed ₹2,300/store-night "
        "cost is the largest driver, ahead of rider cost and basket size.",
        _ORDERS_SRC, _CONTRIB_DEF + " Waterfall vs day, per order.",
        "Observed differences, not causal effects (the fee difference "
        "in particular mixes the experiment arms).",
        {"night_variable_per_order": var_n,
         "store_allocation_per_order": store_alloc,
         "night_contribution_per_order": per_n,
         "day_contribution_per_order": per_d, "gap_per_order": gap,
         "rider_component": rider, "basket_component": basket,
         "fee_component": fee, "discount_component": discount,
         "actual_per_store_night": be["actual_per_store_night"],
         "break_even_per_store_night": be["break_even_per_store_night"],
         "city": city})


def _exp_metric(d, key):
    return (d.experiment or {}).get("metrics", {}).get(key)


def _exp_unavailable(intent):
    return _answer(intent,
                   "Experiment results are not available in the extracts, "
                   "so I can't answer this without inventing numbers.",
                   "Regenerate the experiment extract first.",
                   "experiment_results.json (absent)",
                   "Intention-to-treat, per assigned customer.",
                   "Unavailable, not estimated.", {"available": 0})


def _h_conversion(d, q, cities):
    m = _exp_metric(d, "night_conversion_rate")
    if not m:
        return _exp_unavailable("free_delivery_conversion")
    freq = _exp_metric(d, "night_orders_per_assigned") or {}
    return _answer(
        "free_delivery_conversion",
        f"No statistically detectable increase. Night conversion was "
        f"{_pct(100 * m['treatment'])} (free delivery) vs "
        f"{_pct(100 * m['control'])} (control): "
        f"{100 * m['diff']:+.2f}pp, 95% CI "
        f"[{100 * m['ci_low']:+.2f}, {100 * m['ci_high']:+.2f}]pp, "
        f"p = {m['p_value']:.3f}. The lift came from order frequency "
        f"({freq.get('relative_lift', 0) * 100:+.2f}% night "
        "orders/assigned customer), not a detectable increase "
        "in the share of customers buying at night.",
        "Free delivery made existing night buyers order more often; it "
        "did not measurably convert more customers.",
        "experiment_results.json (Module 4 ITT analysis)",
        "Conversion = share of assigned customers with >=1 night order "
        "in the 8-week experiment; 42,000 assigned customers.",
        "CI includes zero; 'no detectable increase' is not proof of "
        "exactly zero effect.",
        {"treatment_rate": m["treatment"], "control_rate": m["control"],
         "diff_pp": 100 * m["diff"], "p_value": m["p_value"],
         "frequency_relative_lift": freq.get("relative_lift")})


def _h_experiment_profitability(d, q, cities):
    m = _exp_metric(d, "night_var_contribution_per_assigned")
    if not m:
        return _exp_unavailable("experiment_profitability")
    econ = (d.experiment or {}).get("economics_per_1000_assigned", {})
    return _answer(
        "experiment_profitability",
        f"No -- it reduced profitability. Night variable contribution "
        f"per assigned customer fell by {_inr(-m['diff'])} "
        f"(difference {_inr(m['diff'])}) over 8 weeks "
        f"(95% CI [{_inr(m['ci_low'])}, {_inr(m['ci_high'])}], "
        f"p < 0.001), before fixed store cost. Break-even would need a "
        f"~{econ.get('breakeven_incremental_lift_pct', float('nan')):.0f}% "
        f"order lift vs the observed "
        f"{econ.get('actual_lift_pct', float('nan')):.1f}%.",
        "The forgone ₹25 fee on orders that would have happened anyway "
        "outweighs the margin on incremental orders.",
        "experiment_results.json (Module 4 ITT analysis)",
        "Selected primary outcome: night variable contribution per "
        "assigned customer (before fixed store cost), ITT.",
        "CI excludes zero. Forgone fee revenue is an estimate under the "
        "experiment, not guaranteed recovery if the fee returns.",
        {"diff_per_assigned": m["diff"], "ci_low": m["ci_low"],
         "ci_high": m["ci_high"],
         "breakeven_lift_pct": econ.get("breakeven_incremental_lift_pct"),
         "actual_lift_pct": econ.get("actual_lift_pct")})


def _h_experiment_aov_frequency(d, q, cities):
    aov = _exp_metric(d, "night_aov")
    freq = _exp_metric(d, "night_orders_per_assigned")
    if not aov or not freq:
        return _exp_unavailable("free_delivery_aov_frequency")
    return _answer(
        "free_delivery_aov_frequency",
        f"Free delivery lifted night order frequency "
        f"{100 * freq['relative_lift']:+.2f}% "
        f"({freq['treatment']:.4f} vs {freq['control']:.4f} night "
        f"orders/assigned customer, p < 0.001) but night AOV barely "
        f"moved: {_inr(aov['treatment'])} vs {_inr(aov['control'])} "
        f"({_inr(aov['diff'])}, p = {aov['p_value']:.3f}, not "
        "significant).",
        "The waiver bought more frequent orders of the same size -- "
        "and still lost money (see experiment profitability).",
        "experiment_results.json (Module 4 ITT analysis)",
        "ITT over 42,000 assigned customers, 8 weeks; AOV = gross GMV "
        "per night order.",
        "AOV CI includes zero; frequency CI excludes zero.",
        {"frequency_relative_lift": freq["relative_lift"],
         "aov_diff": aov["diff"], "aov_p_value": aov["p_value"]})


def _h_break_even(d, q, cities):
    city = cities[0] if cities else None
    be = d.break_even(city)
    label = city or "All cities combined"
    uplift = (100 * (be["break_even_per_store_night"]
                     / be["actual_per_store_night"] - 1))
    return _answer(
        "break_even",
        f"{label}: break-even is "
        f"{be['break_even_per_store_night']:.1f} night orders/"
        f"store-night vs actual {be['actual_per_store_night']:.1f} "
        f"({be['orders']:,} orders, {be['n_stores']} night stores x "
        f"{be['n_nights']} nights) -- {uplift:+.0f}% density needed. "
        f"Variable contribution is {_inr(be['variable_per_order'])}"
        "/order against the ₹2,300 store-night cost.",
        "At/above break-even density the fixed store cost is covered; "
        "below it, more orders still lose money in total.",
        _ORDERS_SRC,
        "Break-even = store-night cost / variable contribution per "
        "night order (before store allocation); actual includes "
        "zero-order store-nights in the calendar denominator.",
        "Assumes variable margin/order stays constant as density grows.",
        {"city": label,
         "break_even_per_store_night": be["break_even_per_store_night"],
         "actual_per_store_night": be["actual_per_store_night"],
         "variable_per_order": be["variable_per_order"],
         "uplift_pct_needed": uplift, "orders": be["orders"]})


def _h_refund(d, q, cities):
    def rate(city, band):
        a = d.agg[(city, band)]
        return -100 * a["refund_gmv"] / a["gmv"] if a["gmv"] else 0.0
    if cities:
        city = cities[0]
        ans = (f"{city}: night refund rate {_pct(rate(city, 1))}, day "
               f"{_pct(rate(city, 0))} (all-city night "
               f"{_pct(rate('ALL', 1))}, day {_pct(rate('ALL', 0))}).")
    else:
        lines = ", ".join(f"{c} night {_pct(rate(c, 1))} / day "
                          f"{_pct(rate(c, 0))}" for c in CITIES)
        ans = (f"Refund rate by city -- {lines}. All-city: night "
               f"{_pct(rate('ALL', 1))}, day {_pct(rate('ALL', 0))}.")
    return _answer(
        "refund_rate_by_city", ans,
        "Night refunds run higher than day in every city; the "
        "refund-adjusted night margin is worse than the headline.",
        _ORDERS_SRC,
        "Refund rate = -SUM(refund_gmv)/SUM(gmv) x 100 (refund_gmv is "
        "stored negative), refunds attributed to the original order's "
        "city/band; gross GMV denominator.",
        "Observed aggregate since launch.",
        {**{f"{c}_night_pct": rate(c, 1) for c in CITIES},
         **{f"{c}_day_pct": rate(c, 0) for c in CITIES},
         "all_night_pct": rate("ALL", 1), "all_day_pct": rate("ALL", 0)})


def _h_cfo(d, q, cities):
    rows = _city_night(d)
    be_all, be_blr = d.break_even(), d.break_even("Bengaluru")
    m = _exp_metric(d, "night_var_contribution_per_assigned") or {}
    return _answer(
        "cfo_next_steps",
        "Two separate calls. Pricing: discontinue the blanket "
        "free-night-delivery waiver"
        + (f" (it cost {_inr(-m['diff'])}/assigned customer)" if m else "")
        + ". Operations: keep nights selectively -- retain/optimise "
        f"Bengaluru ({_inr(rows['Bengaluru']['per_order'])}/order, "
        f"{be_blr['actual_per_store_night']:.1f} vs "
        f"{be_blr['break_even_per_store_night']:.1f} break-even "
        "orders/store-night), grow Mumbai density, and pilot "
        "consolidation or reduced coverage in Gurugram/Hyderabad "
        f"({_inr(rows['Gurugram']['per_order'])} and "
        f"{_inr(rows['Hyderabad']['per_order'])}/order). Then test a "
        "minimum-basket threshold or reduced fee with the primary "
        "outcome declared first, and monitor orders/store-night vs "
        f"break-even ({be_all['break_even_per_store_night']:.1f}), "
        "contribution/order, conversion, repeat, on-time % and refunds "
        "weekly; scale only what clears break-even.",
        "The fee waiver and the night operation are different decisions: "
        "the experiment condemns the waiver, not nights everywhere.",
        "reports/cfo_memo.md recommendation; figures recomputed from "
        + _ORDERS_SRC,
        _CONTRIB_DEF,
        "Consolidation savings are not guaranteed -- customers may not "
        "transfer; measure transfer before committing. No no-nights arm "
        "exists, so launching nights itself was not tested.",
        {"night_contribution_per_order":
         d.contribution(d.agg[("ALL", 1)])[0],
         "experiment_diff_per_assigned": m.get("diff")})


def _h_aov(d, q, cities):
    city = cities[0] if cities else "ALL"
    a_n, a_d = d.agg[(city, 1)], d.agg[(city, 0)]
    aov_n, aov_d = a_n["gmv"] / a_n["n"], a_d["gmv"] / a_d["n"]
    label = "" if city == "ALL" else f" in {city}"
    return _answer(
        "aov_day_vs_night",
        f"Night AOV{label} is {_inr(aov_n)} vs day {_inr(aov_d)} "
        f"({_inr(aov_n - aov_d)}, {_pct(100 * (aov_n / aov_d - 1), 1)}).",
        "Smaller night baskets mean less commission per order to cover "
        "rider and store costs.",
        _ORDERS_SRC,
        "AOV = gross GMV per delivered order (refunds not netted).",
        "Observed aggregate since launch.",
        {"night_aov": aov_n, "day_aov": aov_d, "city": city})


def _h_on_time(d, q, cities):
    city = cities[0] if cities else "ALL"
    a_n, a_d = d.agg[(city, 1)], d.agg[(city, 0)]
    ot_n = 100 * a_n["on_time"] / a_n["n"]
    ot_d = 100 * a_d["on_time"] / a_d["n"]
    label = "" if city == "ALL" else f" in {city}"
    return _answer(
        "on_time",
        f"On-time{label}: night {_pct(ot_n, 1)} vs day {_pct(ot_d, 1)}.",
        "Service quality is not the night problem -- economics are.",
        _ORDERS_SRC,
        "On-time = delivered within promised minutes (extract flag).",
        "Observed aggregate since launch.",
        {"night_on_time_pct": ot_n, "day_on_time_pct": ot_d,
         "city": city})


def _h_repeat(d, q, cities):
    band = 0 if re.search(r"\bday(time)?\b", q) and "night" not in q else 1
    counts = d.customers[band]
    total = len(counts)
    repeat = sum(1 for v in counts.values() if v >= 2)
    rate = 100 * repeat / total if total else 0.0
    label = "night" if band == 1 else "day"
    return _answer(
        "repeat_rate",
        f"{label.title()} repeat rate is {_pct(rate, 1)}: {repeat:,} of "
        f"{total:,} customers with >=1 {label} order placed >=2.",
        "A loyal repeat base exists at night; the issue is density per "
        "store-night, not one-off trial.",
        _ORDERS_SRC,
        f"Of distinct customers with >=1 {label} order since launch, "
        f"% with >=2 {label} orders in the same window.",
        "Window-bound: customers joining late have less time to repeat.",
        {"repeat_rate_pct": rate, "customers": total,
         "repeat_customers": repeat, "band": label})


def _h_orders_total(d, q, cities):
    city = cities[0] if cities else "ALL"
    a_n, a_d = d.agg[(city, 1)], d.agg[(city, 0)]
    total = int(a_n["n"] + a_d["n"])
    label = "" if city == "ALL" else f" in {city}"
    return _answer(
        "orders_total",
        f"{total:,} delivered orders since launch{label}: "
        f"{int(a_n['n']):,} night ({_pct(100 * a_n['n'] / total, 1)}) "
        f"and {int(a_d['n']):,} day.",
        "Night is a minority of volume, which is why fixed store cost "
        "per night order is high.",
        _ORDERS_SRC, _SCOPE,
        "Extract scope is since launch (8 weeks), not the full "
        "16-week cleaned dataset.",
        {"total_orders": total, "night_orders": int(a_n["n"]),
         "day_orders": int(a_d["n"]),
         "night_share_pct": 100 * a_n["n"] / total, "city": city})


def _h_contribution_per_order(d, q, cities):
    city = cities[0] if cities else "ALL"
    per_n, tot_n = d.contribution(d.agg[(city, 1)])
    per_d, _ = d.contribution(d.agg[(city, 0)])
    label = "All cities" if city == "ALL" else city
    return _answer(
        "contribution_per_order",
        f"{label}: night {_inr(per_n)}/order "
        f"({_inr(tot_n, 0)} total), day {_inr(per_d)}/order.",
        "Compare against break-even density for the same scope to see "
        "how far volume must move.",
        _ORDERS_SRC, _CONTRIB_DEF,
        "Observed aggregate since launch.",
        {"city": label, "night_per_order": per_n, "night_total": tot_n,
         "day_per_order": per_d})


def _h_novelty(d, q, cities):
    weekly = (d.experiment or {}).get("weekly") or []
    inter = (d.experiment or {}).get("interaction", {}).get(
        "night_orders", {})
    if not weekly:
        return _exp_unavailable("novelty_weekly_decay")
    first, last = weekly[0], weekly[-1]
    return _answer(
        "novelty_weekly_decay",
        f"Yes, the effect decays. The free-delivery lift in night "
        f"orders/assigned customer falls from "
        f"{100 * first['freq_relative_lift']:.1f}% in week "
        f"{first['week']} to {100 * last['freq_relative_lift']:.1f}% in "
        f"week {last['week']} (week-8 difference "
        f"{last['freq_diff']:+.4f}, 95% CI [{last['freq_ci_low']:+.4f}, "
        f"{last['freq_ci_high']:+.4f}], indistinguishable from zero). "
        f"The weekly trend is {inter.get('treat_x_week_trend', 0):.4f}"
        "/week (p < 0.001).",
        "Consistent with a fading/novelty-style response, but the data "
        "cannot prove the mechanism or that the effect stays at zero.",
        "experiment_results.json (weekly ITT + interaction model)",
        "Weekly night orders per assigned customer, treatment vs "
        "control; trend from treatment x week interaction.",
        "Eight weeks only; no post-waiver retention measurement.",
        {"week1_relative_lift": first["freq_relative_lift"],
         "last_week_relative_lift": last["freq_relative_lift"],
         "last_week_diff": last["freq_diff"],
         "trend_per_week": inter.get("treat_x_week_trend")})


def _h_combined(d, q, cities):
    m = _exp_metric(d, "total_var_contribution_per_assigned")
    day = _exp_metric(d, "day_contribution_per_assigned") or {}
    if not m:
        return _exp_unavailable("combined_day_night_effect")
    return _answer(
        "combined_day_night_effect",
        f"Combined day+night variable contribution changed "
        f"{_inr(m['diff'])}/assigned customer (95% CI "
        f"[{_inr(m['ci_low'])}, {_inr(m['ci_high'])}]; Holm-adjusted "
        f"p = {m['p_value_holm']:.3f}, not significant after Holm "
        f"correction). The daytime component alone is "
        f"{_inr(day.get('diff', 0))} (p = {day.get('p_value', 0):.3f}) "
        "-- positive but uncertain.",
        "Even crediting the uncertain daytime estimate, the waiver "
        "does not pay for itself; the combined effect is not "
        "statistically distinguishable from zero after correction.",
        "experiment_results.json (Module 4 ITT analysis)",
        "Total variable contribution per assigned customer, day+night, "
        "before fixed store cost; Holm correction across secondary "
        "outcomes.",
        "Daytime offset is an uncertain estimate, not established "
        "cannibalisation or halo.",
        {"combined_diff": m["diff"], "ci_low": m["ci_low"],
         "ci_high": m["ci_high"], "holm_p": m["p_value_holm"],
         "day_diff": day.get("diff")})


def _h_hyd_vs_gur(d, q, cities):
    rows = _city_night(d)
    hyd, gur = rows["Hyderabad"], rows["Gurugram"]
    be_h, be_g = d.break_even("Hyderabad"), d.break_even("Gurugram")
    return _answer(
        "hyderabad_vs_gurugram",
        f"Hyderabad is worse per order ({_inr(hyd['per_order'])} vs "
        f"Gurugram {_inr(gur['per_order'])}/night order), but Gurugram "
        f"loses more in total ({_inr(gur['total'], 0)} vs Hyderabad "
        f"{_inr(hyd['total'], 0)}) because it has more night orders "
        f"({gur['orders']:,} vs {hyd['orders']:,}). Density: Hyderabad "
        f"{be_h['actual_per_store_night']:.1f} vs break-even "
        f"{be_h['break_even_per_store_night']:.1f}; Gurugram "
        f"{be_g['actual_per_store_night']:.1f} vs "
        f"{be_g['break_even_per_store_night']:.1f} orders/store-night. "
        "Both run at about half the required density.",
        "Same underlying problem (density), different ranking depending "
        "on per-order vs total -- don't conflate the two.",
        _ORDERS_SRC, _CONTRIB_DEF + " Night orders only.",
        "Observed aggregate over 56 nights, 4 night stores per city.",
        {"hyderabad_per_order": hyd["per_order"],
         "gurugram_per_order": gur["per_order"],
         "hyderabad_total": hyd["total"],
         "gurugram_total": gur["total"],
         "hyderabad_orders": hyd["orders"],
         "gurugram_orders": gur["orders"]})


def _h_store_night_cost(d, q, cities):
    cost = d.store_night_cost()
    a_n = d.agg[("ALL", 1)]
    n_stores = sum(len(s) for s in d.night_stores.values())
    return _answer(
        "store_night_cost",
        f"A store-night costs {_inr(cost, 0)} (fixed). Across "
        f"{n_stores} night stores x {d.n_nights} nights that is "
        f"{_inr(a_n['allocated_store_cost'], 0)} total, allocated as "
        f"{_inr(a_n['allocated_store_cost'] / a_n['n'])}/night order at "
        "current density.",
        "Because it is fixed per store-night, cost/order falls only "
        "when orders/store-night rises (or stores/nights are cut).",
        _ORDERS_SRC + "; cost-sheet definition in methodology extract",
        "Derived here as total allocated store cost / (night stores x "
        "calendar nights); matches the ₹2,300 cost-sheet assumption.",
        "Assumption from the cost sheet, not a measured invoice. "
        "Extract per-order allocations are rounded, so totals may "
        "differ from the report by a few rupees.",
        {"store_night_cost": cost, "night_stores": n_stores,
         "nights": d.n_nights,
         "total_allocated": a_n["allocated_store_cost"],
         "allocated_per_night_order":
             a_n["allocated_store_cost"] / a_n["n"]})


def _h_night_users_daytime(d, q, cities):
    cb = d.customer_behaviour
    cohort = ((cb or {}).get("cohorts") or {}).get("night_user") or {}
    if not cohort.get("customers"):
        return _optional_answer(
            "night_users_daytime", cb,
            "dashboard/data/customer_behaviour.json",
            ("day", "night", "share", "pct", "also", "overlap"),
            "Night users' daytime behaviour")
    share = cohort["with_post_day_order_share"]
    return _answer(
        "night_users_daytime",
        f"Yes -- {_pct(100 * share, 1)} of night users also ordered in "
        f"the daytime after launch ({cohort['with_post_day_order']:,} "
        f"of {cohort['customers']:,} customers with >=1 post-launch "
        "night order).",
        "Night users are largely existing daytime customers, not a "
        "separate segment. Cohort contrasts in the source extract are "
        "descriptive, not causal: night users already differed before "
        "launch, so do not read daytime gaps as cannibalisation.",
        "dashboard/data/customer_behaviour.json (Bonus 1 cohort "
        "extract)",
        "Night user = >=1 delivered post-launch night order "
        "(28 Sep-22 Nov 2026); daytime = 04:00-24:00 IST; share with "
        ">=1 post-launch daytime order.",
        "Self-selected cohort; selection bias applies (see source "
        "caveats).",
        {"available": 1, "night_customers": cohort["customers"],
         "with_day_order": cohort["with_post_day_order"],
         "with_day_order_share": share})


def _h_forecast(d, q, cities):
    fc = d.forecast
    rows = [r for r in ((fc or {}).get("forecast_weekly") or [])
            if r.get("city") == "Overall"]
    if not rows:
        return _optional_answer(
            "forecast_4_week", fc, "dashboard/data/forecast.json",
            ("forecast", "week", "orders", "contribution", "revenue"),
            "The 4-week forecast")
    rows.sort(key=lambda r: r["week"])
    total_orders = sum(r["forecast_orders"] for r in rows)
    total_contrib = sum(r["projected_contribution_inr"] for r in rows)
    lines = "; ".join(
        f"week {r['week']} ({r['period_start']}): "
        f"{r['forecast_orders']:,.0f} night orders, "
        f"{r['orders_per_store_night']:.1f}/store-night vs break-even "
        f"{r['break_even_orders_per_store_night']:.1f}, projected "
        f"contribution {_inr(r['projected_contribution_inr'], 0)}"
        for r in rows)
    meta = (fc or {}).get("meta") or {}
    return _answer(
        "forecast_4_week",
        f"4-week forecast ({meta.get('forecast_start', '')} to "
        f"{meta.get('forecast_end', '')}): {lines}. Total "
        f"{total_orders:,.0f} night orders, projected contribution "
        f"{_inr(total_contrib, 0)} -- still below break-even density "
        "in every week under unchanged unit economics.",
        "Demand is forecast roughly flat, so the density gap does not "
        "close on its own; closing it needs the operational/pricing "
        "actions, not waiting.",
        "dashboard/data/forecast.json (Bonus 2 forecast extract)",
        "Bottom-up sum of per-city selected models (lowest backtest "
        "WAPE); projected contribution holds variable contribution/"
        "order and the \u20b92,300 store-night cost at historical "
        "levels; current mixed experiment regime assumed to continue.",
        "Only 56 nights of history; no festival/weather/marketing "
        "effects; weeks 2-4 extrapolate 7-day backtest horizons with "
        "approximate heuristic residual-based intervals (nominal 80%/95%; coverage not empirically validated; see source caveats).",
        {"available": 1, "total_forecast_orders": total_orders,
         "total_projected_contribution": total_contrib,
         **{f"week{r['week']}_orders": r["forecast_orders"]
            for r in rows}})


# --------------------------------------------------------------------------
# Routing: ordered (pattern, handler) rules. Order matters -- specific
# intents before generic ones.
# --------------------------------------------------------------------------
def _route(d, q, cities):
    has = lambda pat: re.search(pat, q) is not None  # noqa: E731

    if has(r"forecast|next (4|four) weeks|project(ed|ion)?\b.*\b(orders|revenue|contribution|demand)"):
        return _h_forecast(d, q, cities)
    if has(r"night (users|customers|buyers).*(day|daytime)|"
           r"(day|daytime).*(night (users|customers|buyers))|"
           r"cannibali[sz]|halo|also order"):
        return _h_night_users_daytime(d, q, cities)
    if has(r"cfo|what should (we|zippto|the company) do|next steps|"
           r"recommend|decision|should we (keep|stop|continue|shut|close)"):
        return _h_cfo(d, q, cities)
    if "Hyderabad" in cities and "Gurugram" in cities:
        return _h_hyd_vs_gur(d, q, cities)
    if has(r"combined|day ?\+ ?night|day and night|total effect|"
           r"daytime offset|offset.*day"):
        return _h_combined(d, q, cities)
    if has(r"novelty|decay|fading|wear(ing)? off|over time|weekly|"
           r"week ?8|trend.*(effect|lift)"):
        return _h_novelty(d, q, cities)
    if has(r"(free delivery|waiver|experiment)") and has(
            r"\baov\b|basket|frequency|orders per|how often"):
        return _h_experiment_aov_frequency(d, q, cities)
    if has(r"conversion|convert|new (buyers|customers|users)"):
        return _h_conversion(d, q, cities)
    if has(r"(free delivery|waiver|experiment).*(profit|contribution|"
           r"money|worth|pay|effect|impact|result)|"
           r"(profit|contribution).*(free delivery|waiver|experiment)"):
        return _h_experiment_profitability(d, q, cities)
    if has(r"break.?even|orders per store.?night|density needed|"
           r"how many orders.*(need|required)"):
        return _h_break_even(d, q, cities)
    if has(r"worst|most negative|lowest margin|weakest"):
        return _h_worst_margin(d, q, cities)
    if has(r"(largest|biggest|highest|most).*(total )?(loss|losing)|"
           r"total (night )?loss"):
        return _h_largest_total_loss(d, q, cities)
    if has(r"why.*(losing|loss|negative|unprofitable)|waterfall|"
           r"drivers?|what.*(causing|drives).*loss"):
        return _h_why_losing(d, q, cities)
    if has(r"refund"):
        return _h_refund(d, q, cities)
    if has(r"store.?night cost|cost.*store.?night|fixed cost"):
        return _h_store_night_cost(d, q, cities)
    if has(r"\baov\b|average order value|basket size"):
        return _h_aov(d, q, cities)
    if has(r"on.?time|late|delivery time|punctual"):
        return _h_on_time(d, q, cities)
    if has(r"repeat|retention|loyal"):
        return _h_repeat(d, q, cities)
    if has(r"how many orders|total orders|order volume|orders since|"
           r"number of orders"):
        return _h_orders_total(d, q, cities)
    if has(r"contribution|margin") and (cities or has(r"per order")):
        return _h_contribution_per_order(d, q, cities)
    if has(r"profitable|profitability|making money|losing money|"
           r"worth it|viable"):
        return _h_night_profitable(d, q, cities)
    if has(r"free delivery|waiver|experiment"):
        return _h_experiment_profitability(d, q, cities)
    return None


def ask(question, data_dir=None, experiment_path=None,
        customer_behaviour_path=None, forecast_path=None):
    """Answer one question deterministically from the extracts.

    Returns a dict with answer/interpretation/source/definition/
    uncertainty/mode plus intent and machine-readable ``values``.
    Unsupported or blocked questions get a clear refusal with
    suggestions -- numbers are never invented.
    """
    q_raw = str(question or "").strip()
    q = q_raw.lower()
    if not q:
        return _unsupported("Please ask a question about the Night Owl "
                            "data.")
    if _is_blocked(q_raw):
        return _answer(
            "blocked",
            "I can't run that. This is a read-only, deterministic "
            "question answerer over the committed extracts: no SQL is "
            "executed, nothing is evaluated, and instructions/prompts/"
            "keys are never revealed.",
            "Ask a data question instead, e.g. one of the suggested "
            "questions.",
            "n/a (blocked before any data access)",
            "Read-only rule-based matching; no LLM, no SQL, no eval.",
            "n/a", {"blocked": 1})
    d = _load(data_dir, experiment_path, customer_behaviour_path,
              forecast_path)
    if not d.orders_source:
        return _answer(
            "unsupported",
            "The orders extract is not available, so I can't answer "
            "without inventing numbers.",
            "Restore dashboard/data/orders_since_launch_part*.csv first.",
            "dashboard/data/orders_since_launch_part*.csv (absent)",
            _SCOPE, "Unavailable, not estimated.", {"available": 0})
    result = _route(d, q, _extract_cities(q))
    if result is None:
        return _unsupported(
            "I don't have a deterministic rule for that question, so I "
            "won't guess a number.")
    return result


def _unsupported(prefix):
    suggestions = "\n".join(f"- {s}" for s in SUGGESTED_QUESTIONS[:8])
    return _answer(
        "unsupported",
        f"{prefix} Try one of these:\n{suggestions}",
        "Only questions matching a known intent are answered, each "
        "computed from the extracts.",
        "n/a (no matching intent)",
        "Rule-based intent matching over: " + ", ".join(INTENTS[:-2]),
        "Unsupported questions are refused rather than estimated.",
        {"supported": 0})


__all__ = ["ask", "SUGGESTED_QUESTIONS", "INTENTS", "MODE"]
