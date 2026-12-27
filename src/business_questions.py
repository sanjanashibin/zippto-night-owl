"""
business_questions.py -- Stage 3: answer the 12 official business questions with reproducible SQL.

RUN      python src/business_questions.py            (from the project root; ~10 seconds)

WHAT IT DOES
    1  checks that every required input exists (clear error if not)
    2  fingerprints raw files and Stage 2 outputs (they must be unchanged at the end)
    3  opens DuckDB, exposes the cleaned Parquet tables / audit log / raw orders as views
    4  runs queries/q01 ... q12 (each file can hold several named results: `-- RESULT: name`)
    5  builds the answer table
    6  validates every answer with an INDEPENDENT pandas calculation that starts from the RAW csv files
       (own timestamp conversion, dedup, test filter, city from the store table, margin, refunds, experiment)
       plus reconciliation checks between the SQL results
    7  writes outputs/business_questions.csv|json, docs/07_business_questions.md, docs/09_business_metrics_validation.md
    8  stops with a non-zero exit code if ANY check fails (files are still written so you can see which)

INPUTS   data/clean/*.parquet, data/audit/*.csv|json, raw/orders.csv, stores.csv, experiment_assignment.csv,
         cost_rider_by_hour.csv, cost_sheet.json, questions.md, queries/*.sql
OUTPUTS  outputs/business_questions.csv, outputs/business_questions.json,
         docs/07_business_questions.md, docs/09_business_metrics_validation.md
It never writes to raw/ or data/clean/.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from config import (ROOT, RAW, CLEAN, AUDIT, DOCS, LAUNCH, NIGHT_DATES, STORE_NIGHT_COST, GROSS_MARGIN_RATE,
                    PACKAGING_COST)

QUERIES = ROOT / "queries"
OUT = ROOT / "outputs"

# ============================================================================ 1. required inputs
REQUIRED = ([CLEAN / f"{t}.parquet" for t in ["delivered_orders", "refunds_unique", "refunds_by_order",
                                              "store_night_costs", "experiment_customers", "cancelled_orders"]]
            + [AUDIT / "duplicate_removal_log.csv", AUDIT / "cleaning_summary.json", DOCS / "audit_numbers.json"]
            + [RAW / f for f in ["orders.csv", "stores.csv", "experiment_assignment.csv", "cost_rider_by_hour.csv",
                                 "cost_sheet.json", "questions.md"]]
            + [QUERIES / f"q{i:02d}_{n}.sql" for i, n in enumerate(
                ["delivered_orders", "net_gmv_by_city", "night_order_share", "aov", "on_time", "contribution_margin",
                 "city_night_margin", "night_repeat", "refund_rate", "duplicates", "utc_rows", "experiment_lift"], 1)])
missing = [str(p.relative_to(ROOT)) for p in REQUIRED if not p.exists()]
if missing:
    sys.exit("Missing required input(s):\n  " + "\n  ".join(missing)
             + "\nRun `python src/clean.py` first (it creates data/clean and data/audit), and make sure raw/ holds the dataset.")

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
PROTECTED = [p for p in list((RAW).glob("*")) + list(CLEAN.glob("*.parquet")) if p.is_file()]
HASHES_BEFORE = {str(p): sha(p) for p in PROTECTED}

# ============================================================================ 2. DuckDB views
con = duckdb.connect()
con.execute("SET TimeZone = 'Asia/Kolkata'")           # so hour(ts_ist) reads the IST wall clock
for t in ["delivered_orders", "refunds_unique", "refunds_by_order", "store_night_costs", "experiment_customers"]:
    con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{CLEAN / (t + '.parquet')}')")
con.execute(f"CREATE VIEW dup_log AS SELECT * FROM read_csv('{AUDIT / 'duplicate_removal_log.csv'}', header=true)")
con.execute(f"CREATE VIEW raw_orders AS SELECT * FROM read_csv('{RAW / 'orders.csv'}', header=true, all_varchar=true)")

def run_sql_file(path):
    """A .sql file = optional setup statements, then blocks introduced by `-- RESULT: name`."""
    parts = re.split(r"^-- RESULT: (\w+)[ \t]*$", path.read_text(), flags=re.M)
    if parts[0].strip():
        con.execute(parts[0])
    return {name: con.execute(body).df() for name, body in zip(parts[1::2], parts[2::2])}

SQL_FILES = {i: next(QUERIES.glob(f"q{i:02d}_*.sql")) for i in range(1, 13)}
RES = {i: run_sql_file(p) for i, p in SQL_FILES.items()}
P = lambda i, name="primary": RES[i][name]

wording = {int(m.group(1)): re.sub(r"\*\*", "", m.group(2)).strip()
           for m in re.finditer(r"^(\d+)\. (.*)$", (RAW / "questions.md").read_text(), flags=re.M)}
assert sorted(wording) == list(range(1, 13)), "questions.md must contain 12 numbered questions"

# ============================================================================ 3. answers
def money(x): return f"₹{x:,.2f}"
def by(df, key, col, val): return float(df.loc[df[key] == val, col].iloc[0])

def headline(i):
    r = P(i)
    if i == 1: return f"{int(r.delivered_orders[0]):,} delivered orders"
    if i == 2: return "; ".join(f"{int(x.net_gmv_rank)}. {x.city} {money(x.net_gmv)}" for x in r.itertuples())
    if i == 3: return f"{r.night_share_pct[0]:.2f}% ({int(r.night_orders[0]):,} of {int(r.all_orders_since_launch[0]):,} orders)"
    if i == 4: return f"Night {money(by(r,'period','average_order_value','Night'))}; Day {money(by(r,'period','average_order_value','Day'))}"
    if i == 5: return f"Night {by(r,'period','on_time_pct','Night'):.2f}%; Day {by(r,'period','on_time_pct','Day'):.2f}%"
    if i == 6: return f"Night {money(by(r,'period','margin_per_order','Night'))} per order; Day {money(by(r,'period','margin_per_order','Day'))} per order"
    if i == 7:
        return (f"{r.city[0]} ({money(r.margin_per_night_order[0])} per night order). Ranking, most negative first: "
                + "; ".join(f"{x.city} {money(x.margin_per_night_order)}" for x in r.itertuples()))
    if i == 8: return f"{r.night_repeat_rate_pct[0]:.2f}% ({int(r.repeat_night_customers[0]):,} of {int(r.night_customers[0]):,} night customers)"
    if i == 9: return f"Night {by(r,'period','refund_rate_pct','Night'):.2f}%; Day {by(r,'period','refund_rate_pct','Day'):.2f}%"
    if i == 10: return f"{int(r.duplicate_rows_removed[0]):,} excess duplicate rows"
    if i == 11: return f"{int(r.raw_rows_with_utc_timestamp[0]):,} raw rows"
    if i == 12:
        return (f"Free delivery {r.free_delivery_rate[0]:.4f} vs control {r.control_rate[0]:.4f} night orders per assigned user; "
                f"lift {r.lift_pct[0]:+.2f}%")

META = {
 1: dict(units="orders", sql="q01", filters="status DELIVERED; all 16 weeks; duplicates, test orders, cancelled orders and refund rows excluded",
         num_den="count of rows in delivered_orders (no denominator)",
         explain="Counts the cleaned delivered-orders table. Stage 2 removed duplicate rows and test orders and moved refunds and cancelled orders into their own tables.",
         caveat="Depends on the Stage 2 cleaning rules (dedup by order_id, test orders excluded)."),
 2: dict(units="₹ (rupees), ranked high to low", sql="q02", filters="delivered orders since launch (ts_ist >= 2026-09-28 00:00 IST); refunds linked to their original order",
         num_den="net GMV = delivered GMV - refunded GMV, per city",
         explain="Adds up delivered GMV per city and subtracts the refund amounts linked to those same orders. A refund is counted when its ORIGINAL order is since launch.",
         caveat="Gross GMV is before discounts. Cancelled orders are not in GMV."),
 3: dict(units="% of delivered orders since launch", sql="q03", filters="delivered orders since launch; night = IST hour 0-3",
         num_den="numerator: night orders; denominator: all delivered orders since launch",
         explain="Share of orders placed between 00:00 and 03:59 IST.",
         caveat="Share of orders, not of GMV or margin."),
 4: dict(units="₹ per order (GMV, before discount and refunds)", sql="q04", filters="delivered orders since launch",
         num_den="total GMV / number of delivered orders, per period",
         explain="Average order value for night and day, using GMV as the question requires.",
         caveat="GMV is gross: it does not subtract discounts or refunds."),
 5: dict(units="% of orders delivered within the promised minutes", sql="q05", filters="delivered orders since launch with a delivered_minutes value",
         num_den="numerator: delivered_minutes <= promised_minutes; denominator: orders with a delivered_minutes value (none are missing)",
         explain="On time means delivery took no longer than the promised minutes.",
         caveat="Night orders promise 15 minutes and day orders 10, so the two rates are measured against different promises. Reading 'within' as strictly less than gives different numbers (sensitivity in the SQL result)."),
 6: dict(units="₹ per delivered order", sql="q06", filters="delivered orders since launch; store-night costs from the full 896-store-night grid (empty nights included); NO refund adjustment in the primary figure",
         num_den="total contribution margin / delivered orders, per period",
         explain="Net revenue minus rider cost, packaging and (night only) the fixed night-store cost, which is charged to night orders only.",
         caveat="Primary excludes refunds as approved; refund scenarios B and C are sensitivities, not alternative definitions."),
 7: dict(units="₹ per night order, ranked most negative first", sql="q07", filters="night delivered orders since launch, by city; city store cost = its 4 stores x 56 nights x ₹2,300",
         num_den="city night contribution margin / city night orders",
         explain="The same margin as Q6, but only for night orders and split by city. All four cities are ranked; nothing was assumed in advance.",
         caveat="City ranking is shown under all three refund scenarios in the SQL result."),
 8: dict(units="% of night customers", sql="q08", filters="delivered orders since launch",
         num_den="numerator: customers with >= 2 night orders; denominator: customers with >= 1 night order",
         explain="Of the customers who ordered at night at least once, what share did it again at night.",
         caveat="Alternative reading (2+ orders of any kind among night customers) is reported as a labelled sensitivity."),
 9: dict(units="% of GMV", sql="q09", filters="delivered orders since launch; refunds classified by the ORIGINAL order's time",
         num_den="numerator: refunded GMV of since-launch originals; denominator: GMV of delivered orders since launch (same period)",
         explain="Refunded money as a share of the GMV it came from.",
         caveat="Classifying by the refund row's own timestamp would give different numbers (shown as a labelled non-primary result)."),
 10: dict(units="rows", sql="q10", filters="all raw rows; duplicates = extra rows sharing an order_id",
          num_den="rows - unique order_ids (excess rows, not groups)",
          explain="Every duplicated order id appears exactly twice, so excess rows equal duplicate groups.",
          caveat="The primary count includes 123 refund rows and 17 test rows (dedup runs before test exclusion). Without test rows it is lower by 17."),
 11: dict(units="raw rows", sql="q11", filters="all raw rows, duplicates included; original timestamp text",
          num_den="rows whose created_at ends in 'Z'",
          explain="A trailing Z means the timestamp is written in UTC. All of them come from the legacy POS system.",
          caveat="Counts raw rows, including duplicate, test and refund rows."),
 12: dict(units="night orders per assigned customer; lift in %", sql="q12", filters="all 42,000 assigned customers; night delivered orders since launch",
          num_den="numerator: night orders in the group; denominator: ALL assigned customers in the group (zero-order customers included)",
          explain="The experiment assigned customers, not orders, so every assigned customer counts even if they never ordered (intention-to-treat). Lift = (free rate / control rate - 1) x 100.",
          caveat="A descriptive difference only. No confidence interval, no significance and no causal claim until the Stage 4 analysis."),
}

# ============================================================================ 4. independent reference (pandas, from RAW)
def reference_from_raw():
    """Completely separate calculation: raw csv -> pandas. Shares no cleaning code with src/clean.py or the SQL."""
    cost = json.loads((RAW / "cost_sheet.json").read_text())
    o = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False)
    stores = pd.read_csv(RAW / "stores.csv", dtype=str).set_index("store_id")
    asg = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
    ref = {"raw_rows": len(o), "utc_rows": int(o.created_at.str.endswith("Z").sum()),
           "excess_dup_rows": int(o.duplicated("order_id").sum()),
           "excess_dup_rows_excl_test": int(o[o.is_test == "False"].duplicated("order_id").sum())}
    z = o.created_at.str.endswith("Z")
    clock = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z"))
    o["ist"] = clock + pd.to_timedelta(z.astype(int) * 330, unit="m")        # UTC rows +5:30
    d = o.sort_values("order_id", kind="stable").drop_duplicates("order_id")
    d = d[d.is_test == "False"].copy()
    for c in ["gmv", "discount", "delivery_fee", "promised_minutes"]:
        d[c] = pd.to_numeric(d[c])
    d["delivered_minutes"] = pd.to_numeric(d.delivered_minutes.replace("", np.nan))
    d["city"] = d.store_id.map(stores.city)                                   # city from the store table, not the order's spelling
    deliv = d[d.status == "DELIVERED"].copy()
    ref["q1"] = len(deliv)
    since = deliv[deliv.ist >= LAUNCH].copy()
    since["night"] = since.ist.dt.hour < 4
    since["period"] = np.where(since.night, "Night", "Day")
    refunds = d[d.status == "REFUNDED"].copy()
    refunds["orig"] = refunds.order_id.str[:-2]
    refunds["amt"] = -refunds.gmv
    rs = refunds[refunds.orig.isin(since.order_id)].copy()
    rs["city"] = rs.orig.map(since.set_index("order_id").city)
    rs["period"] = rs.orig.map(since.set_index("order_id").period)
    ref["refunded_total_since"] = float(rs.amt.sum())
    ref["refunded_total_all"] = float(refunds[refunds.orig.isin(deliv.order_id)].amt.sum())
    ref["q2"] = (since.groupby("city").gmv.sum() - rs.groupby("city").amt.sum().reindex(since.city.unique()).fillna(0)).sort_values(ascending=False)
    ref["q3_night"], ref["q3_all"] = int(since.night.sum()), len(since)
    ref["q4"] = since.groupby("period").gmv.mean()
    ref["q4_orders"] = since.groupby("period").size()
    ref["q4_gmv"] = since.groupby("period").gmv.sum()
    since["on_time"] = since.delivered_minutes <= since.promised_minutes
    ref["q5"] = 100 * since.groupby("period").on_time.mean()
    ref["q5_missing"] = int(since.delivered_minutes.isna().sum())
    since["rev"] = GROSS_MARGIN_RATE * (since.gmv - since.discount) + since.delivery_fee
    since["rider"] = since.ist.dt.hour.map(rider)
    night_stores = stores[stores.night_enabled == "True"]
    n_nights = len(NIGHT_DATES)
    fixed_city = night_stores.groupby("city").size() * n_nights * cost["night_store_cost_per_store_per_night_inr"]
    ref["fixed_total"] = float(fixed_city.sum()); ref["fixed_city"] = fixed_city
    ref["eligible_store_nights"] = int(len(night_stores) * n_nights)
    g = since.groupby("period").agg(n=("gmv", "size"), rev=("rev", "sum"), rider=("rider", "sum"))
    pack = cost["packaging_cost_per_order"]
    g["margin_total"] = g.rev - g.rider - pack * g.n - pd.Series({"Night": ref["fixed_total"], "Day": 0.0})
    ref["q6_total"] = g.margin_total; ref["q6"] = g.margin_total / g.n
    nt = since[since.night]
    c = nt.groupby("city").agg(n=("gmv", "size"), rev=("rev", "sum"), rider=("rider", "sum"))
    c["margin_total"] = c.rev - c.rider - pack * c.n - fixed_city
    c["per_order"] = c.margin_total / c.n
    c["refunded"] = rs[rs.period == "Night"].groupby("city").amt.sum().reindex(c.index).fillna(0)
    c["B"] = (c.margin_total - 0.22 * c.refunded) / c.n; c["C"] = (c.margin_total - c.refunded) / c.n
    ref["q7"] = c
    ref_by_period = rs.groupby("period").amt.sum()
    ref["refunded_by_period"] = ref_by_period
    ref["q6_B"] = (g.margin_total - 0.22 * ref_by_period.reindex(g.index).fillna(0)) / g.n
    ref["q6_C"] = (g.margin_total - 1.00 * ref_by_period.reindex(g.index).fillna(0)) / g.n
    ref["q9"] = 100 * ref_by_period.reindex(["Night", "Day"]) / since.groupby("period").gmv.sum().reindex(["Night", "Day"])
    cust = since.groupby("customer_id").agg(night=("night", "sum"), alln=("night", "size"))
    nc = cust[cust.night >= 1]
    ref["q8"] = (len(nc), int((nc.night >= 2).sum()), int((nc.alln >= 2).sum()))
    ref["asg_sizes"] = asg.experiment_group.value_counts()
    grp = asg.set_index("customer_id").experiment_group
    night_by_group = nt.customer_id.map(grp).value_counts()
    ref["q12_rates"] = night_by_group.reindex(ref["asg_sizes"].index).fillna(0) / ref["asg_sizes"]
    ref["q12_lift"] = (ref["q12_rates"]["free_delivery"] / ref["q12_rates"]["control"] - 1) * 100
    ref["q12_assigned"] = len(asg)
    return ref

ref = reference_from_raw()

# ============================================================================ 5. checks
summary = json.loads((AUDIT / "cleaning_summary.json").read_text())
audit_nums = json.loads((DOCS / "audit_numbers.json").read_text())
delivered = pd.read_parquet(CLEAN / "delivered_orders.parquet")
refunds_unique = pd.read_parquet(CLEAN / "refunds_unique.parquet")
exp = pd.read_parquet(CLEAN / "experiment_customers.parquet")
grid = pd.read_parquet(CLEAN / "store_night_costs.parquet")
dup_log = pd.read_csv(AUDIT / "duplicate_removal_log.csv")
raw_asg = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)

checks = []
def check(name, ok, detail="", qs=()):
    checks.append(dict(name=name, status="PASS" if bool(ok) else "FAIL", detail=str(detail), questions=list(qs)))
def close(a, b, tol=1e-6): return bool(np.isclose(a, b, rtol=1e-9, atol=tol))
def close_series(a, b, tol=1e-6): return bool(np.allclose(np.asarray(a, float), np.asarray(b, float), rtol=1e-9, atol=tol))

q1 = int(P(1).delivered_orders[0])
check("Q1 equals the delivered-order count in the Stage 2 summary, the Parquet table and the independent raw-data pandas count",
      q1 == summary["delivered_orders"] == len(delivered) == ref["q1"] == int(P(1).distinct_order_ids[0]), f"{q1:,}", [1])
check("Q1 weekly breakdown sums to Q1 and covers weeks 1-16", int(RES[1]["by_week"].delivered_orders.sum()) == q1 and list(RES[1]["by_week"].week) == list(range(1, 17)), "", [1])

q2 = P(2); q3 = P(3); q4 = P(4); q9 = P(9); q5 = P(5); q6 = P(6); q7 = P(7); q8 = P(8)
check("Q2 city ranking and net GMV equal the independent raw-data calculation",
      list(q2.city) == list(ref["q2"].index) and close_series(q2.net_gmv.values, ref["q2"].values), str(list(q2.city)), [2])
overall_gmv = float(q4.total_gmv.sum()); overall_refunded = float(q9.refunded_gmv.sum())
check("Q2 city net GMV adds up to overall net GMV (all since-launch GMV minus all since-launch refunds)",
      close(q2.net_gmv.sum(), overall_gmv - overall_refunded) and close(q2.gmv.sum(), overall_gmv), f"{q2.net_gmv.sum():,.2f}", [2, 4, 9])
check("Q2/Q9 refunded GMV reconciles with linked refund records (Stage 2 table, delivered orders, raw pandas)",
      close(q2.refunded_gmv.sum(), overall_refunded) and close(overall_refunded, delivered.loc[delivered.is_since_launch, "refund_amount"].sum())
      and close(overall_refunded, refunds_unique.loc[refunds_unique.original_is_since_launch, "refund_amount"].sum()) and close(overall_refunded, ref["refunded_total_since"]),
      f"₹{overall_refunded:,.2f}", [2, 9])
check("Refunds before + since launch = all unique refunds in the Stage 2 summary",
      close(refunds_unique.loc[~refunds_unique.original_is_since_launch, "refund_amount"].sum() + overall_refunded, summary["refunded_gmv_unique"], 0.01), "", [9])
check("Q3 night + day = all delivered orders since launch; equals Stage 2 flags and independent count",
      int(q3.night_orders[0] + q3.day_orders[0]) == int(q3.all_orders_since_launch[0]) == int(q4.orders.sum()) == int(delivered.is_since_launch.sum()) == ref["q3_all"]
      and int(q3.night_orders[0]) == int((delivered.is_night & delivered.is_since_launch).sum()) == ref["q3_night"], f"{int(q3.night_orders[0]):,} + {int(q3.day_orders[0]):,}", [3])
check("Q3 night share is a valid percentage and equals night/all", 0 <= q3.night_share_pct[0] <= 100 and close(q3.night_share_pct[0], 100 * ref["q3_night"] / ref["q3_all"], 1e-9), "", [3])
check("Q4 AOV x orders = GMV for each period, and equals the independent AOV",
      all(close(r.average_order_value * r.orders, r.total_gmv) for r in q4.itertuples())
      and all(close(by(q4, "period", "average_order_value", k), ref["q4"][k], 1e-9) for k in ["Night", "Day"])
      and all(close(by(q4, "period", "total_gmv", k), ref["q4_gmv"][k]) for k in ["Night", "Day"]), "", [4])
check("Q5 percentages lie between 0 and 100, no missing delivery times, denominator documented and independent values match",
      ((q5.on_time_pct >= 0) & (q5.on_time_pct <= 100)).all() and (q5.orders_missing_delivery_time == 0).all() and ref["q5_missing"] == 0
      and (q5.orders_with_delivery_time == q5.orders_since_launch).all()
      and all(close(by(q5, "period", "on_time_pct", k), ref["q5"][k], 1e-9) for k in ["Night", "Day"]), "denominator = orders with delivered_minutes", [5])

# ---- Q6 / margin
fr = RES[6]["fixed_cost_reconciliation"].iloc[0]
check("Q6 fixed night-store cost: grid total = 896 store-nights x ₹2,300 = allocated to orders + cost of empty store-nights = independent raw-store calculation",
      int(fr.eligible_store_nights) == len(grid) == ref["eligible_store_nights"]
      and close(fr.grid_total_fixed_cost, len(grid) * STORE_NIGHT_COST) and close(fr.grid_total_fixed_cost, ref["fixed_total"])
      and close(fr.allocated_to_orders + fr.cost_of_empty_store_nights, fr.grid_total_fixed_cost),
      f"₹{fr.grid_total_fixed_cost:,.0f} over {int(fr.eligible_store_nights)} store-nights; {int(fr.zero_order_store_nights)} empty", [6, 7])
tot = q6.total_contribution_margin
check("Q6 total margin = net revenue - rider - packaging - store cost, per period",
      all(close(r.total_contribution_margin, r.net_revenue - r.rider_cost - r.packaging_cost - r.store_night_cost) for r in q6.itertuples()), "", [6])
check("Q6 total margin equals the sum of the stored order-level contribution_margin (Stage 2) for since-launch orders",
      close(tot.sum(), delivered.loc[delivered.is_since_launch, "contribution_margin"].sum()), f"₹{tot.sum():,.2f}", [6])
check("Q6 per-order margins and order counts equal the independent raw-data pandas calculation",
      all(close(by(q6, "period", "margin_per_order", k), ref["q6"][k], 1e-8) for k in ["Night", "Day"])
      and all(int(by(q6, "period", "orders", k)) == int(ref["q4_orders"][k]) for k in ["Night", "Day"]), "", [6])
check("Q6 overall margin = night + day", close(RES[6]["overall"].total_contribution_margin[0], tot.sum()) and int(RES[6]["overall"].orders[0]) == int(q6.orders.sum()), "", [6])
# ---- Q7
check("Q7 four cities ranked; per-city night margin per order equals the independent calculation",
      len(q7) == 4 and set(q7.city) == set(ref["q7"].index) and all(close(r.margin_per_night_order, ref["q7"].per_order[r.city], 1e-8) for r in q7.itertuples()),
      f"most negative: {q7.city[0]}", [7])
check("Q7 city night margins add up to the overall night margin; city store costs add up to the grid total; night orders add up",
      close(q7.total_margin.sum(), by(q6, "period", "total_contribution_margin", "Night")) and close(q7.store_night_cost.sum(), fr.grid_total_fixed_cost)
      and int(q7.night_orders.sum()) == int(by(q6, "period", "orders", "Night")), "", [7])
check("Q7 city store cost equals (night-enabled stores in the city from stores.csv) x 56 nights x ₹2,300; no store-night is lost per city",
      all(close(r.store_night_cost, ref["fixed_city"][r.city]) and int(r.eligible_store_nights) == round(ref["fixed_city"][r.city] / STORE_NIGHT_COST) for r in q7.itertuples()), "", [7])
# ---- sensitivities
s6, s7 = RES[6]["sensitivity_refund"], RES[7]["sensitivity_refund"]
check("Refund sensitivities B and C (period and city) equal the independent calculation; A equals the primary",
      all(close(by(s6, "period", "scenario_B_margin_per_order", k), ref["q6_B"][k], 1e-8) and close(by(s6, "period", "scenario_C_margin_per_order", k), ref["q6_C"][k], 1e-8)
          and close(by(s6, "period", "scenario_A_primary_margin_per_order", k), ref["q6"][k], 1e-8) for k in ["Night", "Day"])
      and all(close(r.B_minus_22pct_refunds, ref["q7"].B[r.city], 1e-8) and close(r.C_minus_100pct_refunds, ref["q7"].C[r.city], 1e-8) for r in s7.itertuples()), "", [6, 7])
check("Sensitivity refunded GMV by period adds up to total since-launch refunds", close(s6.refunded_gmv.sum(), overall_refunded), "", [6, 9])
# ---- Q8
nc, rep, alt = ref["q8"]
check("Q8 numerator <= denominator; primary numerator <= sensitivity numerator; counts equal the independent calculation",
      int(q8.repeat_night_customers[0]) <= int(q8.night_customers[0]) and int(RES[8]["sensitivity_any_orders"].night_customers_with_2plus_orders_of_any_kind[0]) >= int(q8.repeat_night_customers[0])
      and (int(q8.night_customers[0]), int(q8.repeat_night_customers[0]), int(RES[8]["sensitivity_any_orders"].night_customers_with_2plus_orders_of_any_kind[0])) == (nc, rep, alt),
      f"{rep:,} / {nc:,}", [8])
check("Q8 distribution table adds up to the night customers", int(RES[8]["distribution"].customers.sum()) == int(q8.night_customers[0]), "", [8])
# ---- Q9
check("Q9 refund rates are valid percentages and equal the independent calculation (original-order classification)",
      ((q9.refund_rate_pct >= 0) & (q9.refund_rate_pct <= 100)).all() and all(close(by(q9, "period", "refund_rate_pct", k), ref["q9"][k], 1e-9) for k in ["Night", "Day"])
      and close(q9.gmv.sum(), overall_gmv), "", [9])
# ---- Q10 / Q11
q10 = P(10); rc = RES[10]["raw_cross_check"]
check("Q10 equals the duplicate-removal log, the Stage 2 summary, an independent raw-file count and the Stage 1 audit; excess rows = groups",
      int(q10.duplicate_rows_removed[0]) == len(dup_log) == summary["duplicate_rows_removed"] == int(rc.excess_duplicate_rows[0]) == ref["excess_dup_rows"] == int(audit_nums["excess_rows_by_order_id"])
      and int(q10.duplicate_groups[0]) == int(q10.duplicate_rows_removed[0]), f"{len(dup_log):,}", [10])
check("Q10 disclosure: count without test rows equals the independent count that ignores test rows",
      int(q10.excluding_test_rows[0]) == ref["excess_dup_rows_excl_test"] and int(q10.exact_copies[0]) + int(q10.restamped_copies[0]) == int(q10.duplicate_rows_removed[0]),
      f"{int(q10.of_which_refund_rows[0])} refund rows, {int(q10.of_which_test_rows[0])} test rows included", [10])
q11 = P(11)
check("Q11 equals the Stage 2 raw-timestamp audit, the Stage 1 audit and the independent raw count; all UTC rows are legacy POS",
      int(q11.raw_rows_with_utc_timestamp[0]) == summary["raw_rows_with_z_suffix"] == ref["utc_rows"] == int(audit_nums["raw_rows_with_Z_suffix"])
      and int(q11.raw_rows[0]) == ref["raw_rows"] == summary["raw_rows"]
      and int(RES[11]["breakdown"].utc_rows.sum()) == int(q11.raw_rows_with_utc_timestamp[0])
      and int(RES[11]["breakdown"].loc[RES[11]["breakdown"].source_system == "app", "utc_rows"].sum()) == 0, f"{int(q11.raw_rows_with_utc_timestamp[0]):,}", [11])
# ---- Q12
q12g = RES[12]["by_group"]; q12 = P(12)
check("Q12 includes all assigned customers; group sizes equal the assignment file; zero-order customers are in the denominator",
      int(q12g.assigned_customers.sum()) == int(q12.assigned_customers_in_table[0]) == ref["q12_assigned"] == len(raw_asg)
      and all(int(by(q12g, "experiment_group", "assigned_customers", k)) == int(ref["asg_sizes"][k]) for k in ["free_delivery", "control"])
      and (q12g.customers_with_zero_night_orders > 0).all(), f"{int(q12g.assigned_customers.sum()):,} assigned", [12])
check("Q12 night orders per assigned user and lift equal the independent calculation; night orders match the delivered table",
      all(close(by(q12g, "experiment_group", "night_orders_per_assigned_user", k), ref["q12_rates"][k], 1e-12) for k in ["free_delivery", "control"])
      and close(q12.lift_pct[0], ref["q12_lift"], 1e-9)
      and int(q12g.night_orders.sum()) == int((delivered.is_night & delivered.is_since_launch).sum()), "", [12])
check("Q12 purchasers-only contrast is not what was reported (different denominator)",
      not close(P(12, "contrast_purchasers_only_NOT_USED").night_orders_per_night_buyer.iloc[0], by(q12g, "experiment_group", "night_orders_per_assigned_user", "control")), "", [12])
# ---- timing consistency and protection
check("SQL time filters (hour of ts_ist, launch timestamp) agree with the Stage 2 derived flags",
      int(q3.night_orders[0]) == int((delivered.is_night & delivered.is_since_launch).sum()) and int(q3.all_orders_since_launch[0]) == int(delivered.is_since_launch.sum()), "", [3, 4, 5, 6])
HASHES_AFTER = {str(p): sha(p) for p in PROTECTED}
check("Raw files and Stage 2 Parquet outputs are unchanged by this stage", HASHES_AFTER == HASHES_BEFORE, f"{len(PROTECTED)} files fingerprinted", [])

# ============================================================================ 6. outputs
def clean_df(df):
    df = df.copy()
    for c in df.columns:
        if str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].astype(str)
    return df

def fmt_cell(x):
    if isinstance(x, (int, np.integer)): return f"{int(x):,}"
    if isinstance(x, (float, np.floating)):
        if np.isnan(x): return ""
        return f"{x:,.2f}" if abs(x) >= 1000 else f"{x:,.4f}".rstrip("0").rstrip(".")
    return str(x)

def md_table(df):
    df = clean_df(df)
    out = ["| " + " | ".join(map(str, df.columns)) + " |", "|" + "|".join(["---"] * len(df.columns)) + "|"]
    out += ["| " + " | ".join(fmt_cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(out)

questions_out = []
for i in range(1, 13):
    m = META[i]
    qc = [c for c in checks if i in c["questions"]]
    questions_out.append(dict(question_no=i, question=wording[i], answer=headline(i), units=m["units"], sql_file=f"queries/{SQL_FILES[i].name}",
                              filters=m["filters"], numerator_denominator=m["num_den"], explanation=m["explain"], caveat=m["caveat"],
                              checks_passed=sum(c["status"] == "PASS" for c in qc), checks_total=len(qc),
                              results={k: json.loads(clean_df(v).to_json(orient="records")) for k, v in RES[i].items()}))
WRITE = os.environ.get("ZIPPTO_NO_WRITE") != "1"        # the mutation test sets this so it never overwrites real outputs
if WRITE:
    OUT.mkdir(exist_ok=True)
    pd.DataFrame([{k: v for k, v in q.items() if k != "results"} for q in questions_out]).to_csv(OUT / "business_questions.csv", index=False)
    (OUT / "business_questions.json").write_text(json.dumps(
        dict(definitions=dict(night="IST hour 0-3", since_launch="ts_ist >= 2026-09-28 00:00 IST", margin_primary="no refund adjustment"),
             questions=questions_out, checks=checks), indent=2, default=str))

    # ---- docs/07
    d = ["# Business questions: answers (generated by src/business_questions.py)", "",
         "Primary definitions: night = IST hour 0-3; since launch = `ts_ist >= 2026-09-28 00:00 IST`; delivered, cleaned, non-test orders; "
         "contribution margin = 0.22 x (GMV - discount) + delivery fee - rider cost - ₹7 packaging - night store cost (no refund adjustment). "
         "Run `python src/business_questions.py` to reproduce every number below.", "",
         f"Validation: {sum(c['status'] == 'PASS' for c in checks)} of {len(checks)} checks pass (see `docs/09_business_metrics_validation.md`).", "",
         "## Answer table", "", "| # | question | answer | units |", "|---|---|---|---|"]
    for q in questions_out:
        d.append(f"| {q['question_no']} | {q['question']} | **{q['answer']}** | {q['units']} |")
    for q in questions_out:
        i = q["question_no"]
        d += ["", f"## Q{i}. {q['question']}", "", f"**Answer:** {q['answer']}", "",
              f"- Units: {q['units']}", f"- Filters: {q['filters']}", f"- Numerator / denominator: {q['numerator_denominator']}",
              f"- Explanation: {q['explanation']}", f"- Caveat: {q['caveat']}",
              f"- Validation: {q['checks_passed']} of {q['checks_total']} checks tied to this question pass", "",
              f"**SQL** (`{q['sql_file']}`):", "", "```sql", SQL_FILES[i].read_text().strip(), "```", ""]
        for name, df in RES[i].items():
            d += [f"**Result `{name}`**", "", md_table(df), ""]
    d += ["## Refund sensitivity summary (Q6 / Q7)", "",
          "A = primary (no refund adjustment). B = minus 22% of refunded GMV: the margin lost on refunded goods. "
          "C = minus 100% of refunded GMV: the whole refunded amount is lost. They are scenarios, not definitions; "
          "reality sits between depending on whether goods are recovered and whether a refund is a goodwill credit.", "",
          md_table(RES[6]["sensitivity_refund"]), "", md_table(RES[7]["sensitivity_refund"]), ""]
    (DOCS / "07_business_questions.md").write_text("\n".join(d))

    # ---- docs/09
    v = ["# Business metrics validation (generated by src/business_questions.py)", "",
         "Every SQL answer is compared with an independent pandas calculation that starts from the RAW csv files "
         "(own timestamp conversion, own dedup, city taken from the store table, own margin and refund logic), and with "
         "reconciliation identities between results. Expected values are never typed in.", "",
         f"**{sum(c['status'] == 'PASS' for c in checks)} of {len(checks)} checks pass.**", "",
         "| # | check | result | detail | questions |", "|---|---|---|---|---|"]
    for n_, c in enumerate(checks, 1):
        v.append(f"| {n_} | {c['name']} | **{c['status']}** | {c['detail'].replace('|', '/')} | {', '.join('Q' + str(x) for x in c['questions']) or '-'} |")
    (DOCS / "09_business_metrics_validation.md").write_text("\n".join(v))


print("\n".join(f"{q['question_no']:>2}. {q['answer']}" for q in questions_out))
print()
for c in checks: print(f"{c['status']}  {c['name'][:150]}  {c['detail']}")
failed = [c for c in checks if c["status"] == "FAIL"]
print(f"\n{len(checks) - len(failed)} of {len(checks)} checks passed")
if failed:
    sys.exit(f"{len(failed)} CHECK(S) FAILED: " + "; ".join(c["name"][:80] for c in failed))
