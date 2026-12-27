"""
unit_economics.py -- Stage 4, part 1: why night delivery loses money, and what it would take to break even.

RUN      python src/unit_economics.py
INPUTS   data/clean/delivered_orders.parquet, store_night_costs.parquet (Stage 2 outputs, read only)
OUTPUTS  outputs/stage4/*.csv  (dashboard-ready tables), outputs/stage4/unit_economics.json, docs/11_unit_economics.md

KEY IDEAS (beginner version)
    variable cost  = a cost that appears when an order appears: rider (per order, by hour) + packaging (Rs7)
    fixed cost     = a cost that is paid whether or not anyone orders: Rs2,300 per night-enabled store per night
    variable margin = net revenue - rider - packaging      ("what one order contributes toward fixed costs")
    contribution margin = variable margin - the order's share of the fixed store-night cost
    break-even     = the volume at which total variable margin exactly pays the fixed cost:
                     break-even orders = fixed cost / variable margin per order
    Everything labelled OBSERVED is measured from data. Everything labelled PROJECTION is arithmetic on an
    assumption that is written next to it (mainly: extra orders earn the same average variable margin as today's).
"""
import json
import numpy as np
import pandas as pd

from config import CLEAN, DOCS, GROSS_MARGIN_RATE, STORE_NIGHT_COST, PACKAGING_COST, NIGHT_DATES, WEEK1_START
from stage4_lib import OUT4, REAL_RUN, save_csv, md_table, to_py

K_SCENARIOS = {"A_primary_no_refund_adjustment": 0.0, "B_minus_22pct_of_refunded_gmv": GROSS_MARGIN_RATE,
               "C_minus_100pct_of_refunded_gmv": 1.0}

# ------------------------------------------------------------------ data
delivered = pd.read_parquet(CLEAN / "delivered_orders.parquet")
grid = pd.read_parquet(CLEAN / "store_night_costs.parquet")
d = delivered[delivered.is_since_launch].copy()
d["band"] = np.where(d.ts_ist.dt.hour < 4, "Night", "Day")              # from the IST timestamp
d["goods_margin"] = GROSS_MARGIN_RATE * (d.gmv - d.discount)
d["variable_margin"] = d.net_revenue - d.rider_cost - d.packaging_cost
assert np.allclose(d.goods_margin + d.delivery_fee, d.net_revenue), "net revenue formula mismatch"
assert (d.band == np.where(d.is_night, "Night", "Day")).all()
N_STORE_NIGHTS = len(grid)
FIXED_TOTAL = float(grid.fixed_cost.sum())
assert abs(FIXED_TOTAL - N_STORE_NIGHTS * STORE_NIGHT_COST) < 1e-6
fixed_city = grid.groupby("city").fixed_cost.sum()
nights_city = grid.groupby("city").size()
night, day = d[d.band == "Night"], d[d.band == "Day"]


def sums(df):
    return dict(orders=len(df), gmv=df.gmv.sum(), discount=df.discount.sum(), goods_margin=df.goods_margin.sum(),
                delivery_fee=df.delivery_fee.sum(), net_revenue=df.net_revenue.sum(), rider_cost=df.rider_cost.sum(),
                packaging_cost=df.packaging_cost.sum(), variable_margin=df.variable_margin.sum(),
                refunded_gmv=df.refund_amount.sum())

# ------------------------------------------------------------------ 1. margin build-up (night / day / all)
rows = []
for label, df, fixed in [("Night", night, FIXED_TOTAL), ("Day", day, 0.0), ("All orders", d, FIXED_TOTAL)]:
    s = sums(df); n = s["orders"]
    total_margin = s["variable_margin"] - fixed
    rows.append(dict(period=label, **s, fixed_store_cost=fixed, total_contribution_margin=total_margin,
                     goods_margin_per_order=s["goods_margin"] / n, delivery_fee_per_order=s["delivery_fee"] / n,
                     net_revenue_per_order=s["net_revenue"] / n, rider_cost_per_order=s["rider_cost"] / n,
                     packaging_per_order=s["packaging_cost"] / n, variable_margin_per_order=s["variable_margin"] / n,
                     fixed_store_cost_per_order=fixed / n, contribution_margin_per_order=total_margin / n,
                     variable_cost_share_of_total_cost=(s["rider_cost"] + s["packaging_cost"]) / (s["rider_cost"] + s["packaging_cost"] + fixed),
                     fixed_cost_share_of_total_cost=fixed / (s["rider_cost"] + s["packaging_cost"] + fixed),
                     fixed_cost_pct_of_net_revenue=100 * fixed / s["net_revenue"]))
buildup = save_csv(pd.DataFrame(rows), "margin_buildup.csv")
B = buildup.set_index("period")

# ------------------------------------------------------------------ 2. why night loses: day-minus-night gap per order
gap_rows = []
for name, col in [("goods margin (22% of GMV - discount)", "goods_margin_per_order"), ("delivery fee", "delivery_fee_per_order")]:
    gap_rows.append((name, B.loc["Night", col], B.loc["Day", col], B.loc["Night", col] - B.loc["Day", col]))
gap_rows.append(("= net revenue", B.loc["Night", "net_revenue_per_order"], B.loc["Day", "net_revenue_per_order"], B.loc["Night", "net_revenue_per_order"] - B.loc["Day", "net_revenue_per_order"]))
gap_rows.append(("- rider cost", -B.loc["Night", "rider_cost_per_order"], -B.loc["Day", "rider_cost_per_order"], -(B.loc["Night", "rider_cost_per_order"] - B.loc["Day", "rider_cost_per_order"])))
gap_rows.append(("- packaging", -B.loc["Night", "packaging_per_order"], -B.loc["Day", "packaging_per_order"], 0.0))
gap_rows.append(("= variable margin", B.loc["Night", "variable_margin_per_order"], B.loc["Day", "variable_margin_per_order"], B.loc["Night", "variable_margin_per_order"] - B.loc["Day", "variable_margin_per_order"]))
gap_rows.append(("- fixed store-night cost", -B.loc["Night", "fixed_store_cost_per_order"], 0.0, -B.loc["Night", "fixed_store_cost_per_order"]))
gap_rows.append(("= contribution margin", B.loc["Night", "contribution_margin_per_order"], B.loc["Day", "contribution_margin_per_order"], B.loc["Night", "contribution_margin_per_order"] - B.loc["Day", "contribution_margin_per_order"]))
gap = save_csv(pd.DataFrame(gap_rows, columns=["line", "night_per_order", "day_per_order", "night_minus_day"]), "night_vs_day_gap.csv")
assert abs(gap.night_minus_day.iloc[2] + gap.night_minus_day.iloc[3] + gap.night_minus_day.iloc[4] - gap.night_minus_day.iloc[5]) < 1e-9

# ------------------------------------------------------------------ 3. city economics
city_rows = []
for city in sorted(d.city.unique()):
    for label, df in [("Night", night[night.city == city]), ("Day", day[day.city == city])]:
        s = sums(df); n = s["orders"]
        fixed = float(fixed_city[city]) if label == "Night" else 0.0
        tm = s["variable_margin"] - fixed
        city_rows.append(dict(city=city, period=label, **s, fixed_store_cost=fixed, total_contribution_margin=tm,
                              net_revenue_per_order=s["net_revenue"] / n, variable_margin_per_order=s["variable_margin"] / n,
                              fixed_store_cost_per_order=fixed / n, contribution_margin_per_order=tm / n,
                              eligible_store_nights=int(nights_city[city]) if label == "Night" else np.nan,
                              orders_per_store_night=n / nights_city[city] if label == "Night" else np.nan))
city = save_csv(pd.DataFrame(city_rows), "city_economics.csv")
C = city.set_index(["city", "period"])

# ------------------------------------------------------------------ 4. break-even (overall and per city, refund scenarios)
def break_even(scope, orders, vm_total, refunded, fixed, store_nights, scenario, k):
    vm_adj = (vm_total - k * refunded) / orders
    obs_osn = orders / store_nights
    ok = vm_adj > 0
    be_osn = STORE_NIGHT_COST / vm_adj if ok else np.nan
    return dict(scope=scope, refund_scenario=scenario, night_orders=orders, eligible_store_nights=store_nights,
                variable_margin_per_order=vm_adj, fixed_cost=fixed, observed_orders_per_store_night=obs_osn,
                break_even_orders_per_store_night=be_osn, break_even_night_orders=be_osn * store_nights if ok else np.nan,
                extra_orders_per_store_night_needed=be_osn - obs_osn if ok else np.nan,
                volume_uplift_needed_pct=100 * (be_osn / obs_osn - 1) if ok else np.nan,
                observed_total_margin=vm_total - k * refunded - fixed,
                basis="observed inputs; break-even = PROJECTION (assumes extra orders earn today's average variable margin)")
be_rows = []
for scen, k in K_SCENARIOS.items():
    ns = night
    be_rows.append(break_even("All cities", len(ns), ns.variable_margin.sum(), ns.refund_amount.sum(), FIXED_TOTAL, N_STORE_NIGHTS, scen, k))
    for c in sorted(d.city.unique()):
        nc = night[night.city == c]
        be_rows.append(break_even(c, len(nc), nc.variable_margin.sum(), nc.refund_amount.sum(), float(fixed_city[c]), int(nights_city[c]), scen, k))
be = save_csv(pd.DataFrame(be_rows), "break_even.csv")

# ------------------------------------------------------------------ 5. store-night and store level (OBSERVED)
sn_orders = night.groupby(["store_id", "ist_date"]).agg(night_orders=("order_id", "size"), variable_margin=("variable_margin", "sum")).reset_index()
sn = grid[["store_id", "city", "night_date", "week", "fixed_cost"]].merge(sn_orders, left_on=["store_id", "night_date"], right_on=["store_id", "ist_date"], how="left", validate="1:1")
sn[["night_orders", "variable_margin"]] = sn[["night_orders", "variable_margin"]].fillna(0)
sn["margin_after_fixed_cost"] = sn.variable_margin - sn.fixed_cost
sn["store_night_profitable"] = sn.margin_after_fixed_cost > 0
assert len(sn) == N_STORE_NIGHTS and int(sn.night_orders.sum()) == len(night)
assert abs(sn.margin_after_fixed_cost.sum() - B.loc["Night", "total_contribution_margin"]) < 1e-6
save_csv(sn.drop(columns=["ist_date"]).assign(night_date=sn.night_date.dt.date), "store_night_profitability.csv")

store = sn.groupby(["store_id", "city"]).agg(store_nights=("night_date", "size"), night_orders=("night_orders", "sum"),
        variable_margin=("variable_margin", "sum"), fixed_cost=("fixed_cost", "sum"),
        profitable_store_nights=("store_night_profitable", "sum")).reset_index()
store["total_contribution_margin"] = store.variable_margin - store.fixed_cost
store["margin_per_night_order"] = store.total_contribution_margin / store.night_orders
store["orders_per_store_night"] = store.night_orders / store.store_nights
store["variable_margin_per_order"] = store.variable_margin / store.night_orders
store["break_even_orders_per_store_night"] = STORE_NIGHT_COST / store.variable_margin_per_order
store["share_store_nights_profitable_pct"] = 100 * store.profitable_store_nights / store.store_nights
store["margin_change_if_store_night_ops_closed_no_substitution"] = store.fixed_cost - store.variable_margin   # PROJECTION s=0
store = save_csv(store.sort_values("total_contribution_margin").reset_index(drop=True), "store_economics.csv")

bins = pd.cut(sn.night_orders, [-1, 19, 29, 39, 49, 1e9], labels=["0-19", "20-29", "30-39", "40-49", "50+"])
sn_bins = save_csv(sn.groupby(bins, observed=False).agg(store_nights=("night_date", "size"), mean_orders=("night_orders", "mean"),
        mean_margin_after_fixed_cost=("margin_after_fixed_cost", "mean"), share_profitable_pct=("store_night_profitable", lambda x: 100 * x.mean())
        ).reset_index().rename(columns={"night_orders": "orders_per_store_night_band"}), "store_night_bins.csv")
sn_city = save_csv(sn.groupby("city").agg(store_nights=("night_date", "size"), profitable_store_nights=("store_night_profitable", "sum"),
        share_profitable_pct=("store_night_profitable", lambda x: 100 * x.mean()), min_orders=("night_orders", "min"),
        median_orders=("night_orders", "median"), max_orders=("night_orders", "max")).reset_index(), "store_night_profitability_by_city.csv")

# ------------------------------------------------------------------ 6. weekly and hourly night economics (OBSERVED)
wk = sn.groupby("week").agg(night_orders=("night_orders", "sum"), variable_margin=("variable_margin", "sum"), fixed_cost=("fixed_cost", "sum"),
                            store_nights=("night_date", "size"), profitable_store_nights=("store_night_profitable", "sum")).reset_index()
wk["total_contribution_margin"] = wk.variable_margin - wk.fixed_cost
wk["orders_per_store_night"] = wk.night_orders / wk.store_nights
wk["margin_per_night_order"] = wk.total_contribution_margin / wk.night_orders
weekly = save_csv(wk, "weekly_night_economics.csv")
hr = night.groupby(night.ts_ist.dt.hour).agg(night_orders=("order_id", "size"), net_revenue=("net_revenue", "sum"), rider_cost=("rider_cost", "sum"),
                                              variable_margin=("variable_margin", "sum")).reset_index().rename(columns={"ts_ist": "ist_hour"})
hr["variable_margin_per_order"] = hr.variable_margin / hr.night_orders
hourly = save_csv(hr, "hourly_night_economics.csv")

# ------------------------------------------------------------------ 7. refund scenarios A / B / C
rs_rows = []
for scen, k in K_SCENARIOS.items():
    for scope, df, fixed in [("Night", night, FIXED_TOTAL), ("Day", day, 0.0)] + [(f"Night - {c}", night[night.city == c], float(fixed_city[c])) for c in sorted(d.city.unique())]:
        total = df.variable_margin.sum() - k * df.refund_amount.sum() - fixed
        rs_rows.append(dict(scope=scope, refund_scenario=scen, orders=len(df), refunded_gmv=df.refund_amount.sum(),
                            total_contribution_margin=total, margin_per_order=total / len(df)))
refund_scen = save_csv(pd.DataFrame(rs_rows), "refund_scenarios.csv")

# ------------------------------------------------------------------ 8. what would close the gap (arithmetic levers) and projections
n_night = len(night); loss = -B.loc["Night", "total_contribution_margin"]
levers = save_csv(pd.DataFrame([
    dict(lever="Raise net revenue per night order (e.g. fees/mix), volume unchanged", amount_needed=loss / n_night, unit="Rs per night order", basis="PROJECTION (arithmetic; ignores demand response)"),
    dict(lever="Cut the fixed store-night cost, volume unchanged", amount_needed=100 * loss / FIXED_TOTAL, unit="% of the Rs2,300 cost", basis="PROJECTION (arithmetic)"),
    dict(lever="Grow night orders at today's variable margin per order", amount_needed=float(be.query("scope=='All cities' and refund_scenario.str.startswith('A')").volume_uplift_needed_pct.iloc[0]), unit="% more night orders", basis="PROJECTION (assumes marginal orders earn today's average)"),
    dict(lever="Cut the rider cost per night order (Rs58 now), volume unchanged", amount_needed=loss / n_night, unit="Rs per night order", basis="PROJECTION (arithmetic)")]), "levers_to_break_even.csv")

day_vm_per_order = {c: day[day.city == c].variable_margin.mean() for c in d.city.unique()}
close_rows = []
for c in sorted(d.city.unique()):
    nc = night[night.city == c]
    for s in [0.0, 0.25, 0.5]:
        change = float(fixed_city[c]) - nc.variable_margin.sum() + s * len(nc) * day_vm_per_order[c]
        close_rows.append(dict(city=c, share_of_night_orders_that_move_to_day=s, margin_change_if_night_closed=change,
                               fixed_cost_saved=float(fixed_city[c]), night_variable_margin_lost=nc.variable_margin.sum(),
                               day_variable_margin_gained=s * len(nc) * day_vm_per_order[c],
                               basis="PROJECTION: assumes same customers/orders otherwise, no capacity change, a share s of lost night orders reappears as day orders at the city's average day variable margin"))
closure = save_csv(pd.DataFrame(close_rows), "city_closure_projection.csv")

# ------------------------------------------------------------------ 9. summary json for the dashboard / validator
beA = be[be.refund_scenario.str.startswith("A")].set_index("scope")
summary = dict(
    since_launch_orders=len(d), night_orders=n_night, day_orders=len(day),
    fixed_total=FIXED_TOTAL, store_nights=N_STORE_NIGHTS,
    night=dict(B.loc["Night"].to_dict()), day=dict(B.loc["Day"].to_dict()), all=dict(B.loc["All orders"].to_dict()),
    break_even_all_cities=beA.loc["All cities"].to_dict(),
    break_even_by_city={c: beA.loc[c].to_dict() for c in sorted(d.city.unique())},
    profitable_store_nights=int(sn.store_night_profitable.sum()), share_profitable_store_nights_pct=100 * float(sn.store_night_profitable.mean()),
    loss_total_night=loss)
OUT4.mkdir(parents=True, exist_ok=True)
(OUT4 / "unit_economics.json").write_text(json.dumps(to_py(summary), indent=2))

# ------------------------------------------------------------------ 10. documentation
N, Dd = B.loc["Night"], B.loc["Day"]
if REAL_RUN:
    cityA = be[be.refund_scenario.str.startswith("A") & (be.scope != "All cities")]
    doc = f"""# Unit economics (generated by src/unit_economics.py)

Scope: delivered orders since launch (28 Sep 2026 IST). Night = IST hour 0-3. Refunds are classified by the original order.
Labels: **OBSERVED** = measured from data. **PROJECTION** = arithmetic on a stated assumption, not a forecast.

## Definitions
- Net revenue = 0.22 x (GMV - discount) + delivery fee. Variable margin = net revenue - rider cost - Rs{PACKAGING_COST:.0f} packaging.
- Contribution margin = variable margin - fixed store-night cost (Rs{STORE_NIGHT_COST:,.0f} per night-enabled store per night, charged to night orders only).
- Break-even night orders = fixed cost / variable margin per order. Break-even orders per store-night = Rs{STORE_NIGHT_COST:,.0f} / variable margin per order.

## 1. Night vs day (OBSERVED)
{md_table(buildup[['period','orders','net_revenue_per_order','rider_cost_per_order','packaging_per_order','variable_margin_per_order','fixed_store_cost_per_order','contribution_margin_per_order','total_contribution_margin']])}

Fixed vs variable cost at night: variable costs (rider + packaging) are Rs{N.rider_cost_per_order + N.packaging_per_order:,.2f} per order; fixed store cost is Rs{N.fixed_store_cost_per_order:,.2f} per order, {100 * N.fixed_cost_share_of_total_cost:.1f}% of all night costs and {N.fixed_cost_pct_of_net_revenue:.1f}% of night net revenue.

## 2. Why night loses money (OBSERVED, per order)
{md_table(gap)}

Reading: a night order earns Rs{N.variable_margin_per_order:,.2f} before the fixed cost, which is Rs{Dd.variable_margin_per_order - N.variable_margin_per_order:,.2f} less than a day order (revenue is lower and the rider costs more). Then Rs{N.fixed_store_cost_per_order:,.2f} of store cost per order, which day orders never carry, pushes the night margin to Rs{N.contribution_margin_per_order:,.2f}. The loss is a fixed-cost-over-too-few-orders problem, not negative unit economics.

## 3. City profitability (OBSERVED)
{md_table(city[city.period == 'Night'][['city','orders','eligible_store_nights','orders_per_store_night','variable_margin_per_order','fixed_store_cost_per_order','contribution_margin_per_order','total_contribution_margin']])}

Day margin per order by city: {', '.join(f"{c} Rs{city[(city.city == c) & (city.period == 'Day')].contribution_margin_per_order.iloc[0]:,.2f}" for c in sorted(d.city.unique()))}.

## 4. Break-even (PROJECTION from observed inputs)
{md_table(be[be.refund_scenario.str.startswith('A')][['scope','night_orders','observed_orders_per_store_night','variable_margin_per_order','break_even_orders_per_store_night','break_even_night_orders','volume_uplift_needed_pct']])}

Assumption: extra orders earn today's average variable margin per order and rider cost scales with orders. Observed: {int(sn.store_night_profitable.sum())} of {N_STORE_NIGHTS} store-nights ({100 * sn.store_night_profitable.mean():.1f}%) already cover their own Rs{STORE_NIGHT_COST:,.0f}. By city:

{md_table(sn_city)}

By number of orders in the store-night (OBSERVED):

{md_table(sn_bins)}

## 5. Refund scenarios A / B / C (scenarios, not definitions)
{md_table(refund_scen[refund_scen.scope.isin(['Night','Day'])])}

Break-even orders per store-night under each scenario (all cities): {', '.join(f"{r.refund_scenario[0]} {r.break_even_orders_per_store_night:.1f}" for r in be[be.scope == 'All cities'].itertuples())} (observed {beA.loc['All cities'].observed_orders_per_store_night:.1f}).

## 6. Weekly trend of night economics (OBSERVED)
{md_table(weekly[['week','night_orders','orders_per_store_night','variable_margin','fixed_cost','total_contribution_margin','profitable_store_nights']])}

## 7. What would close the gap (PROJECTION, arithmetic only)
{md_table(levers)}

City closure projection (PROJECTION). Substitution share 0 is the conservative case for closing (every lost night order simply disappears); 0.25 and 0.5 are illustrative upside values, NOT estimated from data. The Rs2,300 per store-night is assumed to be fully avoidable when a store stops night service (contract terms are unknown). Under the Rs25 night fee that every control customer paid, see docs/12 section 9 for city margins:

{md_table(closure.drop(columns=['basis']))}

## 8. Stores (OBSERVED; most loss-making first)
{md_table(store[['store_id','city','night_orders','orders_per_store_night','variable_margin_per_order','break_even_orders_per_store_night','total_contribution_margin','share_store_nights_profitable_pct']])}

## 9. Limits
- Costs of cancelled orders are not modelled. All store cost is treated as night cost, as the cost sheet states.
- Break-even rows are arithmetic projections; they do not say whether more night volume is achievable.
- Rider cost per order is taken from the supplied by-hour schedule; capacity effects are not modelled.
"""
    (DOCS / "11_unit_economics.md").write_text(doc)
print(f"night margin/order {N.contribution_margin_per_order:.2f} | day {Dd.contribution_margin_per_order:.2f} | break-even uplift {beA.loc['All cities'].volume_uplift_needed_pct:.1f}% | outputs in {OUT4}")
