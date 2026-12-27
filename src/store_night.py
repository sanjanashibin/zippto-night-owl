"""
store_night.py -- order-level allocation of the fixed night-store cost.

allocate_store_night_cost(night_orders, night_stores, nights, cost)
    night_orders : one row per delivered NIGHT order with columns
                   order_id, store_id, night_date, city
    night_stores : table of night-enabled stores (store_id, city)
    nights       : every eligible night date (DatetimeIndex)
    cost         : rupees per store-night
Returns (orders_with_cost, store_night_table, reconciliation)

Rules
    1. Grid = every night-enabled store x every eligible night  (896 here).
    2. Each store-night's cost is split equally over that store-night's delivered night orders.
    3. A store-night with ZERO orders has nobody to carry its cost. It stays in the total
       and its cost is split equally over the night orders of the SAME CITY.
    4. Everything reconciles: allocated to orders == total fixed cost.
"""
import numpy as np
import pandas as pd


def allocate_store_night_cost(night_orders, night_stores, nights, cost):
    grid = pd.MultiIndex.from_product([night_stores.store_id, nights], names=["store_id", "night_date"])
    sn = (night_orders.groupby(["store_id", "night_date"]).size()
          .reindex(grid, fill_value=0).rename("n_orders").reset_index()
          .merge(night_stores[["store_id", "city"]], on="store_id", validate="m:1"))
    sn["fixed_cost"] = float(cost)
    sn["is_zero_order"] = sn.n_orders == 0
    sn["rate_per_order"] = np.where(sn.n_orders > 0, cost / sn.n_orders.where(sn.n_orders > 0, np.nan), np.nan)

    # only the cost of empty store-nights is left over, grouped by city
    zero_cost_by_city = sn[sn.is_zero_order].groupby("city").fixed_cost.sum()

    orders = night_orders.merge(sn[["store_id", "night_date", "n_orders"]],
                                on=["store_id", "night_date"], how="left", validate="m:1")
    assert orders.n_orders.notna().all() and (orders.n_orders > 0).all(), \
        "a night order sits on a store-night outside the grid (disabled store or date out of range)"
    orders["store_cost_direct"] = cost / orders.n_orders
    orders_per_city = orders.groupby("city").size()
    share = (zero_cost_by_city / orders_per_city).reindex(orders_per_city.index).fillna(0.0)
    orders["store_cost_zero_night_share"] = orders.city.map(share).fillna(0.0)
    orders["store_cost_alloc"] = orders.store_cost_direct + orders.store_cost_zero_night_share

    total_fixed = len(sn) * float(cost)
    recon = {
        "store_nights": int(len(sn)),
        "zero_order_store_nights": int(sn.is_zero_order.sum()),
        "total_fixed_cost": total_fixed,
        "allocated_direct": float(orders.store_cost_direct.sum()),
        "zero_night_cost": float(sn.loc[sn.is_zero_order, "fixed_cost"].sum()),
        "allocated_zero_night_share": float(orders.store_cost_zero_night_share.sum()),
        "total_allocated": float(orders.store_cost_alloc.sum()),
    }
    recon["difference"] = recon["total_fixed_cost"] - recon["total_allocated"]
    return orders, sn, recon
