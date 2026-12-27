"""
build_dashboard_data.py -- Stage 5: create the self-contained, AGGREGATED data bundle used by the dashboard.

RUN      python src/build_dashboard_data.py        (needs data/clean from src/clean.py, and outputs/ from Stages 3-4)
OUTPUT   dashboard/data/   (this folder is all the deployed app can see: no raw data, no row-level data)
            dashboard_cube.csv     additive measures at city x week x hour-band x experiment-group (no ids)
            dashboard_repeat.csv   repeat-customer COUNTS for every filter scope (repeat rate is not additive)
            + byte-identical copies of the validated Stage 3 / Stage 4 CSV and JSON outputs
            manifest.json          file list, SHA-256, rows, reconciliation totals

WHY A CUBE AND A SEPARATE REPEAT TABLE
    Orders, GMV, margins, on-time counts and refunds are SUMS, so any filter combination can be answered by adding up
    cube rows and then dividing (AOV = GMV / orders ...). Ratios must be recomputed after filtering, never averaged.
    "Repeat rate" counts CUSTOMERS with 2+ orders; a customer can span several weeks or hour bands, so it cannot be
    added up. We therefore pre-count it for every (week option x hour-band option x city x group) the app offers.
    Customers belong to exactly one city and one group (checked below), so city and group CAN be combined by adding.

PRIVACY  the bundle contains no customer id, order id, rider id, timestamp of an order or any other row-level field.
"""
import hashlib
import json
import shutil

import numpy as np
import pandas as pd

from config import ROOT, CLEAN, LAUNCH, STORE_NIGHT_COST

OUT_DIR = ROOT / "dashboard" / "data"
STAGE4 = ROOT / "outputs" / "stage4"

# ---- validated outputs copied byte-for-byte into the bundle (whitelist)
COPY_FROM_STAGE4 = [
    "margin_buildup.csv", "night_vs_day_gap.csv", "city_economics.csv", "break_even.csv", "store_economics.csv",
    "store_night_profitability.csv", "store_night_bins.csv", "store_night_profitability_by_city.csv", "weekly_night_economics.csv",
    "hourly_night_economics.csv", "refund_scenarios.csv", "levers_to_break_even.csv", "city_closure_projection.csv",
    "experiment_design.csv", "experiment_baseline_balance.csv", "experiment_outcomes.csv", "experiment_adjusted.csv",
    "experiment_decomposition.csv", "experiment_night_order_distribution.csv", "experiment_weekly.csv", "experiment_fade_tests.csv",
    "experiment_subgroups.csv", "experiment_guardrails.csv", "experiment_financials.csv", "experiment_weekly_financials.csv",
    "experiment_scenarios.csv", "unit_economics.json", "experiment.json"]
COPY_FROM_OUTPUTS = ["business_questions.csv", "business_questions.json"]

WEEK_OPTIONS = ["since_launch", "all"] + [f"w{w}" for w in range(1, 17)]
BAND_OPTIONS = {"all": None, "night": ["Night 00-03"], "day": ["Daytime 06-21", "Late 22-23", "Early 04-05"],
                "daytime": ["Daytime 06-21"], "late": ["Late 22-23"]}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

d = pd.read_parquet(CLEAN / "delivered_orders.parquet")
assert d.order_id.is_unique and set(d.experiment_group) == {"control", "free_delivery"}
cust_city = d.groupby("customer_id").city.nunique(); cust_grp = d.groupby("customer_id").experiment_group.nunique()
assert (cust_city == 1).all() and (cust_grp == 1).all(), "customers must belong to one city and one group for counts to be additive"

# ------------------------------------------------------------------ cube (additive measures)
d["on_time_i"] = (d.delivered_minutes <= d.promised_minutes).astype(int)
d["refunded_order_i"] = d.has_refund.astype(int)
cube = (d.groupby(["city", "week", "hour_band", "experiment_group"], as_index=False)
          .agg(orders=("order_id", "size"), gmv=("gmv", "sum"), discount=("discount", "sum"), delivery_fee=("delivery_fee", "sum"),
               net_revenue=("net_revenue", "sum"), rider_cost=("rider_cost", "sum"), packaging_cost=("packaging_cost", "sum"),
               store_cost_alloc=("store_cost_alloc", "sum"), on_time_orders=("on_time_i", "sum"), refunded_gmv=("refund_amount", "sum"),
               refunded_orders=("refunded_order_i", "sum")))
for c in ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "store_cost_alloc", "refunded_gmv"]:
    cube[c] = cube[c].round(4)
assert cube.orders.sum() == len(d)

# ------------------------------------------------------------------ repeat counts for every scope
rows = []
for wopt in WEEK_OPTIONS:
    dw = d if wopt == "all" else d[d.week >= 9] if wopt == "since_launch" else d[d.week == int(wopt[1:])]
    for bopt, bands in BAND_OPTIONS.items():
        ds = dw if bands is None else dw[dw.hour_band.isin(bands)]
        if ds.empty:
            continue
        per = ds.groupby(["customer_id", "city", "experiment_group"]).size().rename("n").reset_index()
        g = per.groupby(["city", "experiment_group"]).agg(customers_with_order=("n", "size"), repeat_customers=("n", lambda s: int((s >= 2).sum()))).reset_index()
        g.insert(0, "band_option", bopt); g.insert(0, "week_option", wopt)
        rows.append(g)
repeat = pd.concat(rows, ignore_index=True)

# ------------------------------------------------------------------ reconcile against the validated Stage 3 / Stage 4 results
ue = json.loads((STAGE4 / "unit_economics.json").read_text())
sl = cube[cube.week >= 9]; night = sl[sl.hour_band == "Night 00-03"]; day = sl[sl.hour_band != "Night 00-03"]
mb = pd.read_csv(STAGE4 / "margin_buildup.csv").set_index("period")
assert night.orders.sum() == mb.loc["Night", "orders"] == ue["night_orders"] and day.orders.sum() == mb.loc["Day", "orders"]
assert abs(night.gmv.sum() - mb.loc["Night", "gmv"]) < 1e-3 and abs(day.gmv.sum() - mb.loc["Day", "gmv"]) < 1e-3
night_cm = (night.net_revenue - night.rider_cost - night.packaging_cost - night.store_cost_alloc).sum()
assert abs(night_cm - mb.loc["Night", "total_contribution_margin"]) < 1e-3, (night_cm, mb.loc["Night", "total_contribution_margin"])
assert abs(night.store_cost_alloc.sum() - ue["fixed_total"]) < 1e-3
q8 = repeat[(repeat.week_option == "since_launch") & (repeat.band_option == "night")]
bq = json.loads((ROOT / "outputs" / "business_questions.json").read_text())["questions"]
q8_ref = next(q for q in bq if q["question_no"] == 8)["results"]["primary"][0]
assert int(q8.customers_with_order.sum()) == q8_ref["night_customers"] and int(q8.repeat_customers.sum()) == q8_ref["repeat_night_customers"]
assert float(sl.refunded_gmv.sum()) > 0

# ------------------------------------------------------------------ write the bundle
if OUT_DIR.exists():
    shutil.rmtree(OUT_DIR)
OUT_DIR.mkdir(parents=True)
cube.to_csv(OUT_DIR / "dashboard_cube.csv", index=False)
repeat.to_csv(OUT_DIR / "dashboard_repeat.csv", index=False)
for f in COPY_FROM_STAGE4:
    shutil.copyfile(STAGE4 / f, OUT_DIR / f)
for f in COPY_FROM_OUTPUTS:
    shutil.copyfile(ROOT / "outputs" / f, OUT_DIR / f)

files = {}
for p in sorted(OUT_DIR.iterdir()):
    entry = dict(sha256=sha(p), bytes=p.stat().st_size)
    if p.suffix == ".csv":
        df = pd.read_csv(p); entry.update(rows=len(df), columns=list(df.columns))
    files[p.name] = entry
manifest = dict(
    description="Aggregated, validated data for the Zippto Night Owl dashboard. No customer, order or rider level data.",
    copied_unchanged_from=dict(stage4="outputs/stage4", stage3="outputs/business_questions.*"),
    reconciliation=dict(since_launch_night_orders=int(night.orders.sum()), since_launch_day_orders=int(day.orders.sum()),
                        night_contribution_margin=round(float(night_cm), 2), fixed_store_cost_total=float(ue["fixed_total"]),
                        all_orders_16_weeks=int(cube.orders.sum()), refunded_gmv_since_launch=round(float(sl.refunded_gmv.sum()), 2),
                        night_repeat_customers=int(q8.repeat_customers.sum()), night_customers=int(q8.customers_with_order.sum())),
    files=files)
(OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
print(f"bundle: {len(files)} files, {sum(v['bytes'] for v in files.values()) / 1024:.0f} KB; cube {len(cube)} rows; repeat table {len(repeat)} rows")
print("reconciled with Stage 3/4:", manifest["reconciliation"])
