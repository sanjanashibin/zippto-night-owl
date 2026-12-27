"""
Scenario simulator model (pure functions, transparent assumptions). Everything is a PROJECTION on a stated model.

MODEL (per city that keeps night service)
    night orders          = observed night orders x (1 + volume change %)
    variable margin/order = goods margin per order + night fee - rider cost - packaging - refund drag
        goods margin/order = 22% x (GMV - discount) per night order, as observed in that city
        night fee          = observed average (fee mode 'observed') or the one fee you type (fee mode 'single')
        refund drag        = scenario factor k (A=0, B=22%, C=100%) x observed refunded GMV per night order
    fixed cost            = night store-nights in the city x fixed cost per store-night
    night margin          = night orders x variable margin/order - fixed cost
CITIES THAT STOP NIGHT SERVICE: no night orders, no fixed cost; a chosen share of their observed night orders is
    assumed to reappear as DAY orders earning that city's observed day variable margin per order.
NOT MODELLED: demand response to fees (volume and fee are independent inputs), capacity limits, rider-cost scaling by hour,
    cancelled-order costs, customer habits after changes.
"""
import numpy as np
import pandas as pd

K = {"A": 0.0, "B": 0.22, "C": 1.0}


def build_base(city_econ):
    """Observed per-city inputs from the validated city_economics table (since launch)."""
    n = city_econ[city_econ.period == "Night"].set_index("city")
    d = city_econ[city_econ.period == "Day"].set_index("city")
    b = pd.DataFrame(index=n.index)
    b["orders"] = n.orders
    b["goods_margin_pu"] = n.goods_margin / n.orders
    b["fee_pu"] = n.delivery_fee / n.orders
    b["rider_pu"] = n.rider_cost / n.orders
    b["pack_pu"] = n.packaging_cost / n.orders
    b["refund_pu"] = n.refunded_gmv / n.orders
    b["store_nights"] = n.eligible_store_nights.astype(float)
    b["day_orders"] = d.orders
    b["day_vm_pu"] = d.variable_margin / d.orders
    b["day_vm_total"] = d.variable_margin
    return b


def simulate(base, cities_on, volume_change_pct=0.0, fee_mode="observed", fee=25.0, fixed_per_store_night=2300.0,
             rider_override=None, refund_scenario="A", substitution_pct=0.0):
    k = K[refund_scenario]; rows = []
    for c, r in base.iterrows():
        on = c in cities_on
        if on:
            n = r.orders * (1 + volume_change_pct / 100.0)
            fee_pu = r.fee_pu if fee_mode == "observed" else fee
            rider_pu = r.rider_pu if rider_override is None else rider_override
            vm_pu = r.goods_margin_pu + fee_pu - rider_pu - r.pack_pu - k * r.refund_pu
            fixed = r.store_nights * fixed_per_store_night
            night = n * vm_pu - fixed
            day_gain = 0.0
        else:
            n, vm_pu, fixed, night = 0.0, np.nan, 0.0, 0.0
            day_gain = substitution_pct / 100.0 * r.orders * r.day_vm_pu
        rows.append(dict(city=c, night_service=on, night_orders=n, variable_margin_per_order=vm_pu, fixed_cost=fixed, night_margin=night,
                         store_nights=r.store_nights if on else 0.0, orders_per_store_night=(n / r.store_nights) if on else np.nan,
                         break_even_orders_per_store_night=(fixed_per_store_night / vm_pu) if on and vm_pu > 0 else np.nan,
                         day_margin_from_shifted_orders=day_gain))
    t = pd.DataFrame(rows)
    on = t[t.night_service]
    tot_orders, tot_fixed = on.night_orders.sum(), on.fixed_cost.sum()
    vm_total = (on.night_orders * on.variable_margin_per_order).sum()
    night_total = vm_total - tot_fixed
    sn = on.store_nights.sum()
    # uniform volume change (applied to every operating city) needed for night margin = 0, relative to the CURRENT inputs
    base_vm = (on.night_orders * on.variable_margin_per_order).sum()
    be_change = (tot_fixed / base_vm - 1) * 100 if base_vm > 0 else np.nan
    summary = dict(night_orders=tot_orders, store_nights=sn, orders_per_store_night=(tot_orders / sn) if sn else np.nan, fixed_cost=tot_fixed,
                   variable_margin=vm_total, variable_margin_per_order=(vm_total / tot_orders) if tot_orders else np.nan,
                   night_margin=night_total, night_margin_per_order=(night_total / tot_orders) if tot_orders else np.nan,
                   break_even_orders_per_store_night=(fixed_per_store_night / (vm_total / tot_orders)) if tot_orders and vm_total > 0 else np.nan,
                   volume_change_needed_to_break_even_pct=be_change, day_margin_from_shifted_orders=t.day_margin_from_shifted_orders.sum(),
                   observed_day_variable_margin=base.day_vm_total.sum(),
                   whole_business_margin=night_total + t.day_margin_from_shifted_orders.sum() + base.day_vm_total.sum())
    return t, summary


def margin_curve(base, cities_on, volume_range, **kw):
    pts = []
    for v in volume_range:
        _, s = simulate(base, cities_on, volume_change_pct=v, **kw)
        pts.append((v, s["night_margin"], s["orders_per_store_night"]))
    return pd.DataFrame(pts, columns=["volume_change_pct", "night_margin", "orders_per_store_night"])
