"""
validate.py -- Stage 2: INDEPENDENT checks of the cleaned data.

HOW IT IS INDEPENDENT
    clean.py is written in pandas. This file re-derives the key facts a different way:
    DuckDB SQL reading the RAW CSVs directly (own timestamp parser, own dedup, own revenue,
    rider-cost and store-night formulas), plus plain Python (csv module, zipfile, hashlib).
    Expected values are never typed in. They come from (a) the raw files, (b) the SQL
    re-derivation, or (c) the Stage 1 audit file docs/audit_numbers.json, which is used as a
    RECONCILIATION TARGET: differences are reported, never forced.

RUN     python src/validate.py        (after python src/clean.py)
OUTPUT  a "Stage 2" block inside VALIDATION_LOG.md (replaced on every run) and data/audit/validation_results.json
FAILURE The first failed check is recorded, the log is written, then an AssertionError stops the run.
"""
import csv
import hashlib
import os
import json
import re
import zipfile
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

from config import (ROOT, RAW, CLEAN, AUDIT, DOCS, LAUNCH, FIRST_NIGHT, LAST_NIGHT, NIGHT_DATES, STORE_NIGHT_COST,
                    GROSS_MARGIN_RATE, PACKAGING_COST, CITY_MAP, HOUR_BAND_BY_HOUR)
from store_night import allocate_store_night_cost

results = []                                  # (area, check, status, detail)
HASHES_AT_START = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(RAW.iterdir()) if p.is_file()}
LOG = Path(os.environ.get("ZIPPTO_VALIDATION_LOG", ROOT / "VALIDATION_LOG.md"))
RESULTS_JSON = Path(os.environ.get("ZIPPTO_RESULTS_JSON", AUDIT / "validation_results.json"))
BEGIN, END = "<!-- STAGE2:BEGIN -->", "<!-- STAGE2:END -->"

def write_log():
    rows = ["| # | area | check | result | detail |", "|---|---|---|---|---|"]
    for i, (area, name, status, detail) in enumerate(results, 1):
        rows.append(f"| {i} | {area} | {name} | **{status}** | {detail} |")
    passed = sum(r[2] == "PASS" for r in results)
    block = (f"{BEGIN}\n## Stage 2 validation (src/validate.py)\n\n"
             f"Checks run: {len(results)}; passed: {passed}; failed: {len(results) - passed}\n\n" + "\n".join(rows) + f"\n{END}")
    text = LOG.read_text() if LOG.exists() else "# VALIDATION LOG\n"
    if BEGIN in text:
        text = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda m: block, text, flags=re.S)
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    LOG.write_text(text)
    RESULTS_JSON.write_text(json.dumps(
        [dict(area=a, check=c, status=s, detail=d) for a, c, s, d in results], indent=2))

def check(area, name, ok, detail=""):
    ok = bool(ok)
    results.append((area, name, "PASS" if ok else "FAIL", str(detail).replace("|", "/")))
    print(("PASS " if ok else "FAIL ") + f"[{area}] {name} {detail}")
    if not ok:
        write_log()
        raise AssertionError(f"VALIDATION FAILED: [{area}] {name} {detail}")

def read(name): return pd.read_parquet(CLEAN / f"{name}.parquet")
delivered, cancelled = read("delivered_orders"), read("cancelled_orders")
ref_u, ref_o = read("refunds_unique"), read("refunds_by_order")
sn, exp = read("store_night_costs"), read("experiment_customers")
dup_log = pd.read_csv(AUDIT / "duplicate_removal_log.csv")
test_log = pd.read_csv(AUDIT / "test_orders_excluded.csv")
summary = json.loads((AUDIT / "cleaning_summary.json").read_text())

raw_stores = pd.read_csv(RAW / "stores.csv", dtype=str); raw_riders = pd.read_csv(RAW / "riders.csv", dtype=str)
raw_cust = pd.read_csv(RAW / "customers.csv", dtype=str); raw_asg = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
cost = json.loads((RAW / "cost_sheet.json").read_text())

# ---------------------------------------------------------------- DuckDB re-derivation from RAW
con = duckdb.connect()
q = lambda sql: con.execute(sql).df()
con.execute(f"CREATE VIEW raw_orders AS SELECT * FROM read_csv('{RAW / 'orders.csv'}', header=true, all_varchar=true)")
con.execute(f"CREATE VIEW rider_cost AS SELECT CAST(hour AS INT) AS hour, CAST(rider_cost_per_order AS DOUBLE) AS rider_cost FROM read_csv('{RAW / 'cost_rider_by_hour.csv'}', header=true, all_varchar=true)")
con.execute("""
CREATE VIEW o AS SELECT order_id, customer_id, store_id, rider_id, city, created_at, source_system, status,
    CAST(gmv AS DOUBLE) AS gmv, CAST(discount AS DOUBLE) AS discount, CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    CAST(promised_minutes AS INT) AS promised, TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes, is_test,
    CASE WHEN source_system = 'app' THEN 0 ELSE 1 END AS pr,
    CASE WHEN created_at LIKE '%Z' THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
         ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END AS wall
FROM raw_orders""")
con.execute("CREATE VIEW d AS SELECT * EXCLUDE (rn) FROM (SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY pr) AS rn FROM o) WHERE rn = 1")
con.execute("CREATE VIEW dd AS SELECT * FROM d WHERE is_test = 'False' AND status = 'DELIVERED'")
con.execute("CREATE VIEW dc AS SELECT * FROM d WHERE is_test = 'False' AND status = 'CANCELLED'")
con.execute("CREATE VIEW dr AS SELECT * FROM d WHERE is_test = 'False' AND status = 'REFUNDED'")

# ================================================================ 1. raw files unchanged
with zipfile.ZipFile(RAW / "acciojob_dataset_data_analyst.zip") as z:
    zip_names = [nm for nm in z.namelist() if not nm.endswith("/")]
    same = {nm: hashlib.sha256(z.read(nm)).hexdigest() == hashlib.sha256((RAW / nm.split("/")[-1]).read_bytes()).hexdigest() for nm in zip_names}
check("raw", "every raw file is byte-identical to the file inside the original ZIP", all(same.values()) and len(same) == 9, f"{sum(same.values())}/{len(same)} files")
raw_ids = [r[0] for r in csv.reader(open(RAW / "orders.csv", newline=""))]       # csv-module view of the raw file (line 1 = header)
raw_created = [r[5] for r in csv.reader(open(RAW / "orders.csv", newline=""))]

# ================================================================ 2. row waterfall (SQL vs pandas outputs)
w = q("""SELECT (SELECT count(*) FROM raw_orders) AS raw_rows, (SELECT count(*) FROM d) AS unique_ids,
         (SELECT count(*) FROM d WHERE is_test='True') AS test_unique,
         (SELECT count(*) FROM dd) AS delivered, (SELECT count(*) FROM dc) AS cancelled, (SELECT count(*) FROM dr) AS refunds,
         (SELECT count(*) FROM d WHERE is_test='False' AND status NOT IN ('DELIVERED','CANCELLED','REFUNDED')) AS other_status""").iloc[0]
check("rows", "SQL raw row count equals csv-module row count", w.raw_rows == len(raw_ids) - 1, f"{w.raw_rows:,}")
check("rows", "no unknown statuses", w.other_status == 0)
check("rows", "duplicates removed = raw - unique order_ids (SQL) = duplicate log rows", len(dup_log) == w.raw_rows - w.unique_ids == summary["duplicate_rows_removed"], f"{len(dup_log):,}")
check("rows", "test orders excluded (unique) = SQL count = test log rows", len(test_log) == w.test_unique == summary["test_unique_orders_excluded"], f"{len(test_log):,}")
check("rows", "waterfall: raw - duplicates - tests = delivered + cancelled + refunds",
      w.raw_rows - len(dup_log) - len(test_log) == len(delivered) + len(cancelled) + len(ref_u), f"{w.raw_rows - len(dup_log) - len(test_log):,}")
check("rows", "delivered / cancelled / refund counts equal the SQL counts", (len(delivered), len(cancelled), len(ref_u)) == (w.delivered, w.cancelled, w.refunds),
      f"{len(delivered):,} / {len(cancelled):,} / {len(ref_u):,}")

# reconciliation targets from Stage 1 (reported, not forced)
audit_n = json.loads((DOCS / "audit_numbers.json").read_text())
pairs = {"rows_total": w.raw_rows, "unique_order_ids": w.unique_ids, "excess_rows_by_order_id": len(dup_log),
         "exact_full_row_excess": summary["duplicates_exact_copies"], "refund_unique_rows": len(ref_u),
         "refund_unique_full": summary["refunds_full"], "refund_unique_partial": summary["refunds_partial"],
         "raw_rows_with_Z_suffix": summary["raw_rows_with_z_suffix"], "tentative_delivered_orders_all_16_weeks": len(delivered),
         "eligible_store_nights": len(sn), "zero_order_store_nights": int(sn.is_zero_order.sum()), "assigned_customers": len(exp)}
diffs = {k: (audit_n[k], int(v)) for k, v in pairs.items() if k in audit_n and int(audit_n[k]) != int(v)}
compared = [k for k in pairs if k in audit_n]
check("rows", "Stage 1 audit numbers reconcile with the pipeline", not diffs, f"{len(compared)} figures compared; differences: {diffs or 'none'}")

# ================================================================ 3. keys, tests, refunds, statuses
check("keys", "one row per order_id in delivered, in cancelled, and in refund records",
      delivered.order_id.is_unique and cancelled.order_id.is_unique and ref_u.refund_id.is_unique)
check("keys", "delivered and cancelled order ids are disjoint", set(delivered.order_id).isdisjoint(cancelled.order_id))
test_ids = set(q("SELECT order_id FROM d WHERE is_test='True'").order_id)
all_ids = set(delivered.order_id) | set(cancelled.order_id) | set(ref_u.refund_id) | set(ref_u.original_order_id)
check("tests", "no flagged test order id appears in any analytical table", test_ids.isdisjoint(all_ids), f"{len(test_ids)} test ids checked")
check("tests", "no id starts with 'T' and no customer id contains TEST (all analytical tables)",
      not any(i.startswith("T") for i in all_ids) and not pd.concat([delivered.customer_id, cancelled.customer_id, ref_u.customer_id, exp.customer_id]).str.upper().str.contains("TEST").any())
check("refunds", "no refund row (-R id) or negative GMV in delivered orders", not delivered.order_id.str.endswith("-R").any() and (delivered.gmv > 0).all())
check("refunds", "delivered table has status DELIVERED only; cancelled table CANCELLED only", set(delivered.status) == {"DELIVERED"} and set(cancelled.status) == {"CANCELLED"})
check("refunds", "every refund links to a delivered original order", ref_u.original_order_id.isin(delivered.order_id).all() and (ref_u.refund_id.str[:-2] == ref_u.original_order_id).all())
check("refunds", "no duplicate original orders after aggregation", ref_o.original_order_id.is_unique and ref_o.n_refund_records.sum() == len(ref_u))
sqlref = q("""SELECT count(*) AS n, sum(abs(r.gmv)) AS amt,
    sum(CASE WHEN abs(x.gmv - abs(r.gmv)) <= 0.01 THEN 1 ELSE 0 END) AS full_n,
    sum(CASE WHEN x.gmv - abs(r.gmv) > 0.01 THEN 1 ELSE 0 END) AS partial_n
    FROM dr r JOIN dd x ON x.order_id = substr(r.order_id, 1, length(r.order_id) - 2)""").iloc[0]
check("refunds", "refund count, GMV and full/partial split agree with independent SQL",
      sqlref.n == len(ref_u) and abs(sqlref.amt - ref_u.refund_amount.sum()) < 1e-6 and sqlref.full_n == summary["refunds_full"] and sqlref.partial_n == summary["refunds_partial"],
      f"{int(sqlref.n):,} refunds; full {int(sqlref.full_n)}, partial {int(sqlref.partial_n)}, GMV Rs{sqlref.amt:,.2f}")
check("refunds", "full + partial + unclassified + over = unique refunds",
      summary["refunds_full"] + summary["refunds_partial"] + summary["refunds_unclassified"] + summary["refunds_over"] == len(ref_u) and summary["refunds_unclassified"] == 0 and summary["refunds_over"] == 0)
raw_ref_amt = q("SELECT sum(abs(gmv)) AS s, count(*) AS n FROM o WHERE status='REFUNDED'").iloc[0]
dup_ref_amt = q("""SELECT sum(abs(o.gmv)) AS s FROM o WHERE status='REFUNDED'""").s[0] - q("SELECT sum(abs(gmv)) AS s FROM d WHERE status='REFUNDED'").s[0]
check("refunds", "raw refund GMV - duplicate refund GMV = unique refund GMV", abs(raw_ref_amt.s - dup_ref_amt - ref_u.refund_amount.sum()) < 1e-6, f"raw {int(raw_ref_amt.n):,} rows")
check("refunds", "refunds preserved on delivered orders (sum matches) and delivered rows not multiplied",
      abs(delivered.refund_amount.sum() - ref_u.refund_amount.sum()) < 1e-6 and len(delivered) == w.delivered)

# ================================================================ 4. orphans and cities
for name, df in [("delivered", delivered), ("cancelled", cancelled)]:
    check("joins", f"{name}: no orphan customer/store/rider ids",
          df.customer_id.isin(raw_cust.customer_id).all() and df.store_id.isin(raw_stores.store_id).all() and df.rider_id.isin(raw_riders.rider_id).all())
check("joins", "dimension keys are unique (customers, stores, riders, assignment)", raw_cust.customer_id.is_unique and raw_stores.store_id.is_unique and raw_riders.rider_id.is_unique and raw_asg.customer_id.is_unique)
store_city = raw_stores.set_index("store_id").city
for name, df in [("delivered", delivered), ("cancelled", cancelled)]:
    check("cities", f"{name}: all cities canonical and equal to the store's city",
          set(df.city) <= set(CITY_MAP.values()) and (df.city == df.store_id.map(store_city)).all(), f"{sorted(df.city.unique())}")
check("cities", "every raw spelling is covered by the mapping (no fuzzy matching)", q("SELECT DISTINCT trim(lower(city)) AS c FROM raw_orders").c.isin(CITY_MAP.keys()).all())

# ================================================================ 5. timestamps
wall = q("SELECT DISTINCT order_id, created_at, wall FROM o")
def compare_time(df, label, idcol="order_id", created="created_at", ts="ts_ist"):
    m = df.merge(wall, left_on=[idcol, created], right_on=["order_id", "created_at"], how="left", validate="m:1", suffixes=("", "_w"))
    ok_wall = (m[ts].dt.tz_localize(None) == pd.to_datetime(m.wall)).all()
    check("time", f"{label}: ts_ist equals the independent SQL conversion for every row", ok_wall and m.wall.notna().all(), f"{len(m):,} rows")
    return m
compare_time(delivered, "delivered"); compare_time(cancelled, "cancelled")
compare_time(ref_u.rename(columns={"refund_created_at": "created_at", "refund_ts_ist": "ts_ist"}), "refund rows", idcol="refund_id")
for name, df in [("delivered", delivered), ("cancelled", cancelled)]:
    raw_clock = pd.to_datetime(df.created_at.str.replace("T", " ").str.rstrip("Z"))
    off = (df.ts_ist.dt.tz_localize(None) - raw_clock).dt.total_seconds() / 60
    check("time", f"{name}: UTC rows moved by exactly +330 min once; IST rows by 0 (no double conversion)",
          (off[df.ts_is_utc_stamped] == 330).all() and (off[~df.ts_is_utc_stamped] == 0).all() and (df.ts_is_utc_stamped == df.created_at.str.endswith("Z")).all(), f"{int(df.ts_is_utc_stamped.sum()):,} UTC-stamped rows")
    check("time", f"{name}: timestamps are tz-aware Asia/Kolkata and never null", str(df.ts_ist.dt.tz) == "Asia/Kolkata" and df.ts_ist.notna().all())
    check("time", f"{name}: hour/date/week/night/band derived from ts_ist and consistent",
          (df.ist_hour == df.ts_ist.dt.hour).all() and (df.is_night == (df.ist_hour < 4)).all() and (df.hour_band == df.ist_hour.map(HOUR_BAND_BY_HOUR)).all()
          and (df.week == (df.ist_date - pd.Timestamp("2026-08-03")).dt.days // 7 + 1).all() and not df.loc[df.ist_hour == 4, "is_night"].any())
    check("time", f"{name}: launch flag = ts_ist >= 28 Sep 00:00 IST, boundary clean",
          (df.is_since_launch == (df.ts_ist >= LAUNCH.tz_localize("Asia/Kolkata"))).all()
          and df.loc[df.is_since_launch, "ts_ist"].min() >= LAUNCH.tz_localize("Asia/Kolkata") and df.loc[~df.is_since_launch, "ts_ist"].max() < LAUNCH.tz_localize("Asia/Kolkata"))
nd = delivered[delivered.is_night]
disabled = set(raw_stores.loc[raw_stores.night_enabled == "False", "store_id"])
check("night", "no night-window delivered orders before launch", nd.is_since_launch.all(), f"{len(nd):,} night orders")
check("night", "no night orders at night-disabled stores", not nd.store_id.isin(disabled).any())
check("night", "no night orders outside 28 Sep-22 Nov; no delivered/cancelled order dated 23 Nov", nd.ist_date.between(FIRST_NIGHT, LAST_NIGHT).all()
      and delivered.ist_date.max() <= LAST_NIGHT and cancelled.ist_date.max() <= LAST_NIGHT)
check("night", "raw_row_number points at the right line of orders.csv (delivered, cancelled, refunds)",
      all(raw_ids[r - 1] == i and raw_created[r - 1] == c for df, rc in [(delivered, "raw_row_number"), (cancelled, "raw_row_number")]
          for r, i, c in zip(df[rc], df.order_id, df.created_at))
      and all(raw_ids[r - 1] == i for r, i in zip(ref_u.refund_raw_row_number, ref_u.refund_id)))

# ================================================================ 6. revenue / cost reproduction (independent SQL)
con.execute(f"""CREATE VIEW night_alloc AS SELECT order_id, {STORE_NIGHT_COST} / count(*) OVER (PARTITION BY store_id, CAST(wall AS DATE)) AS alloc
               FROM dd WHERE hour(wall) < 4""")
con.execute(f"CREATE VIEW p AS SELECT * FROM read_parquet('{CLEAN / 'delivered_orders.parquet'}')")
v = q(f"""SELECT count(*) AS n_sql, count(p.order_id) AS n_match,
   max(abs((0.22 * (s.gmv - s.discount) + s.delivery_fee) - p.net_revenue)) AS d_net,
   max(abs(rc.rider_cost - p.rider_cost)) AS d_rider,
   max(abs(coalesce(na.alloc, 0) - p.store_cost_direct)) AS d_alloc,
   max(abs((0.22 * (s.gmv - s.discount) + s.delivery_fee) - rc.rider_cost - 7.0 - coalesce(na.alloc, 0) - p.contribution_margin)) AS d_margin
   FROM dd s LEFT JOIN p USING (order_id) LEFT JOIN rider_cost rc ON hour(s.wall) = rc.hour LEFT JOIN night_alloc na USING (order_id)""").iloc[0]
check("money", "SQL and pipeline have the same delivered orders", v.n_sql == v.n_match == len(delivered), f"{int(v.n_sql):,}")
check("money", "constants come from cost_sheet.json (0.22 / Rs7 / Rs2,300)", (GROSS_MARGIN_RATE, PACKAGING_COST, STORE_NIGHT_COST) == (0.22, 7.0, 2300.0) == (cost["gross_margin_on_goods"], cost["packaging_cost_per_order"], cost["night_store_cost_per_store_per_night_inr"]))
check("money", "net revenue, rider cost, store-night allocation and margin reproduce independently",
      max(v.d_net, v.d_rider, v.d_alloc, v.d_margin) < 1e-8, f"max abs diff net {v.d_net:.1e}, rider {v.d_rider:.1e}, alloc {v.d_alloc:.1e}, margin {v.d_margin:.1e}")
check("money", "contribution margin keeps the primary (no refund adjustment) definition and refund amounts are kept separately",
      np.allclose(delivered.contribution_margin, delivered.net_revenue - delivered.rider_cost - delivered.packaging_cost - delivered.store_cost_alloc) and (delivered.refund_amount >= 0).all())

# ================================================================ 7. store-night grid and reconciliation
n_night_stores = int((raw_stores.night_enabled == "True").sum())
expected_grid = n_night_stores * ((LAST_NIGHT - FIRST_NIGHT).days + 1)
check("store-night", "grid has every night-enabled store x every eligible date, once", len(sn) == expected_grid and not sn.duplicated(["store_id", "night_date"]).any()
      and set(sn.store_id) == set(raw_stores.loc[raw_stores.night_enabled == "True", "store_id"]) and sn.night_date.nunique() == len(NIGHT_DATES),
      f"{n_night_stores} stores x {len(NIGHT_DATES)} nights = {len(sn)}")
fixed_total = len(sn) * cost["night_store_cost_per_store_per_night_inr"]
check("store-night", "total fixed cost = store-nights x Rs2,300", abs(sn.fixed_cost.sum() - fixed_total) < 1e-6, f"Rs{fixed_total:,.0f}")
alloc_total = delivered.store_cost_alloc.sum()
check("store-night", "allocated cost on orders = total fixed cost (overall)", abs(alloc_total - fixed_total) < 1e-6, f"allocated Rs{alloc_total:,.2f}")
bycity = delivered.groupby("city").store_cost_alloc.sum()
fixed_city = sn.groupby("city").fixed_cost.sum()
check("store-night", "allocated cost = fixed cost in every city", np.allclose(bycity.sort_index(), fixed_city.sort_index()), {c: round(bycity[c], 2) for c in bycity.index})
check("store-night", "each store-night with orders gives its orders exactly Rs2,300 in total",
      np.allclose(sn.loc[~sn.is_zero_order, "cost_allocated_to_own_orders"], sn.loc[~sn.is_zero_order, "fixed_cost"]))
check("store-night", "order-level allocation differs by store-night (not one flat average)", delivered.loc[delivered.is_night, "store_cost_alloc"].nunique() > 20,
      f"{delivered.loc[delivered.is_night, 'store_cost_alloc'].nunique()} distinct values")
check("store-night", "day orders carry no store cost", (delivered.loc[~delivered.is_night, "store_cost_alloc"] == 0).all())
# synthetic zero-order test: empty one store-night in a COPY and prove the rule still reconciles
night_orders = delivered.loc[delivered.is_night, ["order_id", "store_id", "ist_date", "city"]].rename(columns={"ist_date": "night_date"})
night_stores = raw_stores[raw_stores.night_enabled == "True"].rename(columns={"city": "city"})
victim = sn.sort_values(["store_id", "night_date"]).iloc[250]
mask = (night_orders.store_id == victim.store_id) & (night_orders.night_date == victim.night_date)
t_orders, t_sn, t_rec = allocate_store_night_cost(night_orders[~mask], night_stores, NIGHT_DATES, cost["night_store_cost_per_store_per_night_inr"])
same_city = t_orders[t_orders.city == victim.city]
expected_share = cost["night_store_cost_per_store_per_night_inr"] / len(same_city)
check("store-night", "synthetic zero-order store-night: cost kept, spread over the same city's night orders, totals reconcile",
      t_rec["zero_order_store_nights"] == 1 and abs(t_rec["difference"]) < 1e-6 and np.allclose(same_city.store_cost_zero_night_share, expected_share)
      and (t_orders[t_orders.city != victim.city].store_cost_zero_night_share == 0).all(),
      f"emptied {victim.store_id} on {pd.Timestamp(victim.night_date).date()} ({int(mask.sum())} orders); share Rs{expected_share:.4f} per {victim.city} night order")

# ================================================================ 8. experiment table
check("experiment", "one row per assigned customer, all assigned customers present", len(exp) == len(raw_asg) and exp.customer_id.is_unique and set(exp.customer_id) == set(raw_asg.customer_id), f"{len(exp):,}")
check("experiment", "group sizes equal the raw assignment file", exp.experiment_group.value_counts().to_dict() == raw_asg.experiment_group.value_counts().to_dict(), str(exp.experiment_group.value_counts().to_dict()))
con.execute(f"CREATE VIEW asg AS SELECT * FROM read_csv('{RAW / 'experiment_assignment.csv'}', header=true, all_varchar=true)")
zero_sql = q("""SELECT count(*) AS n FROM asg a WHERE NOT EXISTS (SELECT 1 FROM dd WHERE dd.customer_id = a.customer_id AND dd.wall >= TIMESTAMP '2026-09-28 00:00:00')""").n[0]
zero_night_sql = q("""SELECT count(*) AS n FROM asg a WHERE NOT EXISTS (SELECT 1 FROM dd WHERE dd.customer_id = a.customer_id AND dd.wall >= TIMESTAMP '2026-09-28 00:00:00' AND hour(dd.wall) < 4)""").n[0]
check("experiment", "customers with zero orders since launch stay in the table (count equals independent SQL)", (exp.orders_since_launch == 0).sum() == zero_sql > 0, f"{int(zero_sql):,} zero-order, {int(zero_night_sql):,} zero-night-order customers")
check("experiment", "customer-level order totals equal the delivered table", exp.orders_since_launch.sum() == delivered.is_since_launch.sum() and exp.night_orders_since_launch.sum() == (delivered.is_night & delivered.is_since_launch).sum()
      and (exp.night_orders_since_launch == 0).sum() == zero_night_sql)
check("experiment", "no missing values in experiment outcome columns", not exp[[c for c in exp.columns if "since_launch" in c or c.startswith("pre_")]].isna().any().any())
check("experiment", "assignment date is the launch date for everyone", (exp.assigned_at == LAUNCH).all())

# ================================================================ 9. audit logs
dl = dup_log
kept_rows = set(dl.kept_raw_row_number)
check("audit", "duplicate log: every removed row has a different, existing retained row with the same order_id and identical business fields",
      (dl.removed_raw_row_number != dl.kept_raw_row_number).all() and all(raw_ids[r - 1] == i for r, i in zip(dl.kept_raw_row_number, dl.order_id))
      and all(raw_ids[r - 1] == i for r, i in zip(dl.removed_raw_row_number, dl.order_id)) and dl.business_fields_identical.all() and dl.removed_raw_row_number.is_unique)
check("audit", "exact + re-stamped = removed duplicates; reasons recorded", set(dl.reason) <= {"exact copy of kept row", "same order re-stamped (timestamp format/source/city spelling only)"}
      and (dl.reason == "exact copy of kept row").sum() == summary["duplicates_exact_copies"], f"{(dl.reason == 'exact copy of kept row').sum():,} exact, {(dl.reason != 'exact copy of kept row').sum():,} re-stamped")
check("audit", "test log: unique test ids, flagged is_test, none left in analytical tables", test_log.order_id.is_unique and (test_log.is_test == True).all() and set(test_log.order_id) == test_ids
      and summary["test_rows_in_raw"] == len(test_log) + int(dl.is_test_row.sum()), f"{summary['test_rows_in_raw']} raw test rows = {len(test_log)} unique + {int(dl.is_test_row.sum())} duplicate copies")
check("audit", "raw files (incl. the ZIP copy) have the same SHA-256 at the end of validation as at the start", {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(RAW.iterdir()) if p.is_file()} == HASHES_AT_START, f"{len(HASHES_AT_START)} files")

write_log()
print(f"\nALL {len(results)} CHECKS PASSED")
