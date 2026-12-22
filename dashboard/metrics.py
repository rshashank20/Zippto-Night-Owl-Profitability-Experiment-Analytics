"""Dashboard metric helpers (pure Pandas, unit-testable).

Repeat rate is always recalculated from order rows inside the active
filter context: of the distinct customers with >=1 order in the frame,
the share with >=2 orders in that same frame. Percentages are never
averaged across segments.
"""


def repeat_rate(frame):
    """% of distinct customers in `frame` with >=2 orders in `frame`."""
    if frame.empty:
        return 0.0
    per_customer = frame.groupby("customer_id").size()
    return float(100 * (per_customer >= 2).mean())


def night_repeat_rate(frame):
    """Q8 metric: repeat rate among night orders in `frame` only."""
    return repeat_rate(frame[frame.band == "night"])
