"""Filtering and KPI maths for the dashboard. Pure pandas, no Streamlit.
Everything additive (orders, GMV, costs, on-time counts, refunds) comes from summing cube rows; ratios are recomputed
AFTER summing (AOV = GMV / orders, on-time % = on-time orders / orders ...). Repeat rate comes from precomputed customer counts."""
import numpy as np
import pandas as pd

LAUNCH_WEEK = 9
NIGHT = "Night 00-03"
WEEK_START = pd.Timestamp("2026-08-03")

BAND_OPTIONS = {"All hours": "all", "Night (00:00-03:59)": "night", "Day (all other hours)": "day",
                "Daytime (06:00-21:59)": "daytime", "Late evening (22:00-23:59)": "late"}
BAND_MEMBERS = {"all": None, "night": [NIGHT], "day": ["Daytime 06-21", "Late 22-23", "Early 04-05"],
                "daytime": ["Daytime 06-21"], "late": ["Late 22-23"]}


def week_options():
    opts = {"Since launch (weeks 9-16)": "since_launch", "All 16 weeks": "all"}
    for w in range(1, 17):
        start = WEEK_START + pd.Timedelta(days=7 * (w - 1))
        tag = " - night service live" if w >= LAUNCH_WEEK else ""
        opts[f"Week {w} ({start:%d %b}){tag}"] = f"w{w}"
    return opts


def filter_cube(cube, cities, week_opt, band_opt, groups):
    m = cube.city.isin(list(cities)) & cube.experiment_group.isin(list(groups))
    if week_opt == "since_launch":
        m &= cube.week >= LAUNCH_WEEK
    elif week_opt.startswith("w"):
        m &= cube.week == int(week_opt[1:])
    bands = BAND_MEMBERS[band_opt]
    if bands is not None:
        m &= cube.hour_band.isin(bands)
    return cube[m]


def kpis(df):
    """KPI dictionary for a (filtered) cube slice. Ratios are None when the denominator is zero."""
    o = float(df.orders.sum())
    s = {c: float(df[c].sum()) for c in ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "store_cost_alloc",
                                         "on_time_orders", "refunded_gmv", "refunded_orders"]}
    vm = s["net_revenue"] - s["rider_cost"] - s["packaging_cost"]
    cm = vm - s["store_cost_alloc"]
    div = lambda a, b: (a / b) if b else None
    return dict(orders=int(o), gmv=s["gmv"], aov=div(s["gmv"], o), net_revenue=s["net_revenue"], variable_margin=vm, store_cost=s["store_cost_alloc"],
                contribution_margin=cm, margin_per_order=div(cm, o), variable_margin_per_order=div(vm, o),
                on_time_pct=div(100 * s["on_time_orders"], o), refund_rate_pct=div(100 * s["refunded_gmv"], s["gmv"]),
                refunded_gmv=s["refunded_gmv"], delivery_fee=s["delivery_fee"], discount=s["discount"],
                rider_cost=s["rider_cost"], packaging_cost=s["packaging_cost"])


def repeat_kpi(rep, cities, week_opt, band_opt, groups):
    r = rep[(rep.week_option == week_opt) & (rep.band_option == band_opt) & rep.city.isin(list(cities)) & rep.experiment_group.isin(list(groups))]
    n, k = int(r.customers_with_order.sum()), int(r.repeat_customers.sum())
    return dict(customers=n, repeat_customers=k, repeat_rate_pct=(100 * k / n) if n else None)


def by_dimension(df, dim):
    """Per-city / per-band / per-week table of the same KPIs (for charts and tables)."""
    rows = []
    for key, g in df.groupby(dim):
        rows.append({dim: key, **kpis(g)})
    return pd.DataFrame(rows)
