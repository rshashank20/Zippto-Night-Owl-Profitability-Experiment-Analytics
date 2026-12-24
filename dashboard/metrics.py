"""Dashboard metric helpers (pure Pandas, unit-testable).

Repeat rate is always recalculated from order rows inside the active
filter context: of the distinct customers with >=1 order in the frame,
the share with >=2 orders in that same frame. Percentages are never
averaged across segments.
"""

STORE_NIGHT_COST = 2300.0
PACKAGING_COST = 7.0
# Night-enabled stores per city (16 total, 4 per city; stores.csv).
NIGHT_STORES_PER_CITY = 4


def repeat_rate(frame):
    """% of distinct customers in `frame` with >=2 orders in `frame`."""
    if frame.empty:
        return 0.0
    per_customer = frame.groupby("customer_id").size()
    return float(100 * (per_customer >= 2).mean())


def night_repeat_rate(frame):
    """Q8 metric: repeat rate among night orders in `frame` only."""
    return repeat_rate(frame[frame.band == "night"])


def refund_rate(frame):
    """Refunded GMV (attributed to original order) / gross GMV, %."""
    if frame.empty or frame.gmv.sum() == 0:
        return 0.0
    return float(-100 * frame.refund_gmv.sum() / frame.gmv.sum())


def break_even(frame_night, n_nights, n_stores):
    """Actual vs break-even night orders per store-night.

    Break-even = store-night cost / variable contribution per night order
    (contribution before allocated store cost). Returns dict or None when
    the frame is empty; break_even is None when variable contribution is
    non-positive (break-even unreachable at any volume).
    """
    if frame_night.empty or n_nights <= 0 or n_stores <= 0:
        return None
    var_per_order = float(
        (frame_night.contribution + frame_night.allocated_store_cost).mean())
    actual = len(frame_night) / (n_nights * n_stores)
    if var_per_order <= 0:
        return {"actual": actual, "break_even": None,
                "var_per_order": var_per_order}
    return {"actual": actual,
            "break_even": STORE_NIGHT_COST / var_per_order,
            "var_per_order": var_per_order}


def inr_compact(x, decimals=2):
    """Indian compact currency: crore / lakh, else Indian grouping."""
    sign = "-" if x < 0 else ""
    ax = abs(x)
    if ax >= 1e7:
        return f"{sign}₹{ax / 1e7:,.{decimals}f} Cr"
    if ax >= 1e5:
        return f"{sign}₹{ax / 1e5:,.{decimals}f} L"
    return f"{sign}₹{indian_group(ax, decimals)}"


def indian_group(x, decimals=0):
    """Format with Indian digit grouping (1,73,726)."""
    s = f"{x:,.{decimals}f}"
    if "." in s:
        whole, frac = s.split(".")
    else:
        whole, frac = s, None
    digits = whole.replace(",", "")
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return whole + (f".{frac}" if frac else "")


def observed_orders_per_store_night(night_orders, n_calendar_nights,
                                    n_night_stores):
    """Night orders / complete store-night calendar in scope.

    Denominator includes zero-order store-nights: calendar nights in the
    selected week range x night-enabled stores in selected cities.
    """
    denom = n_calendar_nights * n_night_stores
    return float(night_orders / denom) if denom else 0.0


def simulator_defaults(night_frame, n_calendar_nights, n_night_stores):
    """Observed night averages for simulator defaults (actual extract
    discount/delivery_fee; no estimates)."""
    if night_frame.empty:
        return {"sim_aov": 0.0, "sim_discount": 0.0, "sim_fee": 0.0,
                "sim_rider": 58.0, "sim_orders": 0.1,
                "sim_fixed": STORE_NIGHT_COST}
    return {
        "sim_aov": float(night_frame.gmv.mean()),
        "sim_discount": float(night_frame.discount.mean()),
        "sim_fee": float(night_frame.delivery_fee.mean()),
        "sim_rider": float(night_frame.rider_cost.mean()),
        "sim_orders": observed_orders_per_store_night(
            len(night_frame), n_calendar_nights, n_night_stores),
        "sim_fixed": STORE_NIGHT_COST,
    }


def simulate_contribution(aov, discount, fee, rider, orders_per_store_night,
                          fixed_store_cost):
    """Simulated contribution/order + break-even volume (or None)."""
    var = 0.22 * (aov - discount) + fee - rider - PACKAGING_COST
    contrib = var - (fixed_store_cost / orders_per_store_night
                     if orders_per_store_night else 0.0)
    be = fixed_store_cost / var if var > 0 else None
    return contrib, be

# redeploy trigger
