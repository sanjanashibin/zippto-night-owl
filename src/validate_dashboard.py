"""
validate_dashboard.py -- Stage 5: independent tests of the dashboard.

WHAT IS TESTED (each group is independent of the code under test)
    A  bundle: byte-identical copies of the validated Stage 3/4 outputs; cube and repeat table re-derived with DuckDB SQL
       straight from the row-level Stage 2 Parquet (different code path from the builder and from the app)
    B  KPI reconciliation: numbers the app shows == Stage 3/4 files read directly from outputs/
    C  filter correctness: the real app is driven headlessly (Streamlit AppTest) through 10 filter combinations;
       what it computes is compared with an independent SQL calculation (incl. repeat rate, empty scopes, drill-down)
    D  scenario simulator: formula re-implemented here from row-level data; presets; properties (break-even => margin 0 ...)
    E  missing / invalid data: the app is started on deliberately broken copies of the bundle and must show a clear error,
       never a traceback and never any KPI
    F  privacy: no customer / order / rider level columns or identifiers in the bundle, the code or anything rendered;
       the app also runs from a copy that contains ONLY the dashboard folder (no raw data, no Stage 2 outputs)
    G  startup: a real `streamlit run` server starts, answers its health check and serves the page
    H  deployment files and formatting helpers

RUN      python src/validate_dashboard.py          (about 2-3 minutes; needs data/clean, outputs/, dashboard/data)
ENV      ZIPPTO_DASHBOARD_APP_DIR  test a different copy of dashboard/ (used only by src/test_dashboard_checks.py)
OUTPUT   a "Stage 5" block in VALIDATION_LOG.md (unless ZIPPTO_NO_LOG=1). Exit code 1 on the first failure.
"""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from config import ROOT, CLEAN, STORE_NIGHT_COST

APP_DIR = Path(os.environ.get("ZIPPTO_DASHBOARD_APP_DIR", ROOT / "dashboard"))
OUT3, OUT4 = ROOT / "outputs", ROOT / "outputs" / "stage4"
LOG = ROOT / "VALIDATION_LOG.md"; BEGIN, END = "<!-- STAGE5:BEGIN -->", "<!-- STAGE5:END -->"
NO_LOG = os.environ.get("ZIPPTO_NO_LOG") == "1"
checks = []

def write_log():
    if NO_LOG:
        return
    rows = ["| # | area | check | result | detail |", "|---|---|---|---|---|"]
    rows += [f"| {i} | {a} | {n} | **{s}** | {d.replace('|', '/')} |" for i, (a, n, s, d) in enumerate(checks, 1)]
    block = f"{BEGIN}\n## Stage 5 validation (src/validate_dashboard.py)\n\nChecks: {len(checks)}; passed: {sum(c[2] == 'PASS' for c in checks)}\n\n" + "\n".join(rows) + f"\n{END}"
    t = LOG.read_text()
    t = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda m: block, t, flags=re.S) if BEGIN in t else t.rstrip() + "\n\n" + block + "\n"
    LOG.write_text(t)

def check(area, name, ok, detail=""):
    checks.append((area, name, "PASS" if bool(ok) else "FAIL", str(detail)))
    print(("PASS " if ok else "FAIL ") + f"[{area}] {name} {detail}", flush=True)
    if not ok:
        write_log(); sys.exit(f"DASHBOARD VALIDATION FAILED: [{area}] {name} {detail}")

def close(a, b, tol=1e-6, rtol=1e-9): return bool(np.isclose(a, b, rtol=rtol, atol=tol))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

sys.path.insert(0, str(APP_DIR))
from lib import data as appdata, fmt as appfmt, sim as appsim, kpi as appkpi        # the code under test   # noqa: E402
from streamlit.testing.v1 import AppTest                                                # noqa: E402

DATA = APP_DIR / "data"
FORBIDDEN_COLS = {"customer_id", "order_id", "rider_id", "refund_id", "original_order_id", "raw_row_number", "created_at", "ts_ist"}
ID_RE = re.compile(r"\bO\d{7}(?:-R)?\b|\bC\d{6}\b|\bC_TEST\w*|\bR[A-Z]{3}\d{3}\b|\bT\d{7}\b")

# ---------------------------------------------------------------- independent SQL on the row-level Parquet
con = duckdb.connect(); con.execute("SET TimeZone='Asia/Kolkata'")
con.execute(f"CREATE VIEW dv AS SELECT *, (date_diff('day', DATE '2026-08-03', CAST(ts_ist AS DATE)) // 7 + 1) AS wk, hour(ts_ist) AS hr, "
            f"CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END AS ontime FROM read_parquet('{CLEAN / 'delivered_orders.parquet'}')")
LAUNCH_SQL = "ts_ist >= TIMESTAMPTZ '2026-09-28 00:00:00+05:30'"
BAND_SQL = {"all": "TRUE", "night": "hr < 4", "day": "hr >= 4", "daytime": "hr BETWEEN 6 AND 21", "late": "hr >= 22"}

def where(cities, week, band, groups):
    q = lambda xs: ",".join("'" + x + "'" for x in xs) or "NULL"
    w = LAUNCH_SQL if week == "since_launch" else "TRUE" if week == "all" else f"wk = {int(week[1:])}"
    return f"city IN ({q(cities)}) AND experiment_group IN ({q(groups)}) AND {w} AND {BAND_SQL[band]}"

def indep_kpis(cities, week, band, groups):
    wh = where(cities, week, band, groups)
    r = con.execute(f"SELECT count(*) n, coalesce(sum(gmv),0) gmv, coalesce(sum(net_revenue),0) nr, coalesce(sum(rider_cost),0) rider, coalesce(sum(packaging_cost),0) pack, "
                    f"coalesce(sum(store_cost_alloc),0) store, coalesce(sum(ontime),0) ot, coalesce(sum(refund_amount),0) ref FROM dv WHERE {wh}").fetchone()
    n, gmv, nr, rider, pack, store, ot, ref = r
    rep = con.execute(f"WITH s AS (SELECT customer_id, count(*) c FROM dv WHERE {wh} GROUP BY 1) SELECT count(*), count(*) FILTER (WHERE c >= 2) FROM s").fetchone()
    cm = nr - rider - pack - store
    return dict(orders=n, gmv=gmv, aov=gmv / n if n else None, net_revenue=nr, contribution_margin=cm, margin_per_order=cm / n if n else None, variable_margin_per_order=(nr - rider - pack) / n if n else None,
                on_time_pct=100 * ot / n if n else None, refund_rate_pct=100 * ref / gmv if gmv else None, customers=rep[0], repeat_customers=rep[1],
                repeat_rate_pct=100 * rep[1] / rep[0] if rep[0] else None)

# ================================================================ A. bundle
problems = appdata.validate_bundle(DATA)
check("A bundle", "bundle passes the app's own integrity validation (checksums, columns, ranges, cross-file consistency)", not problems, problems[:2])
mf = json.loads((DATA / "manifest.json").read_text())
check("A bundle", "every file in the bundle is listed in the manifest with a matching independent SHA-256, and nothing else is in the folder",
      {p.name for p in DATA.iterdir()} - {"manifest.json"} == set(mf["files"]) and all(sha(DATA / k) == v["sha256"] for k, v in mf["files"].items()), f"{len(mf['files'])} files")
copied = [k for k in mf["files"] if (OUT4 / k).exists() or (OUT3 / k).exists()]
check("A bundle", "every Stage 3 / Stage 4 file in the bundle is byte-identical to the validated original in outputs/",
      len(copied) == len(mf["files"]) - 2 and all(sha(DATA / k) == sha((OUT4 / k) if (OUT4 / k).exists() else (OUT3 / k)) for k in copied), f"{len(copied)} files compared")
cube = pd.read_csv(DATA / "dashboard_cube.csv")
sql = con.execute("SELECT city, wk AS week, CASE WHEN hr<4 THEN 'Night 00-03' WHEN hr BETWEEN 4 AND 5 THEN 'Early 04-05' WHEN hr<22 THEN 'Daytime 06-21' ELSE 'Late 22-23' END AS hour_band, experiment_group, "
                  "count(*) orders, sum(gmv) gmv, sum(net_revenue) net_revenue, sum(rider_cost) rider_cost, sum(packaging_cost) packaging_cost, sum(store_cost_alloc) store_cost_alloc, sum(ontime) on_time_orders, sum(refund_amount) refunded_gmv "
                  "FROM dv GROUP BY ALL").df()
m = cube.merge(sql, on=["city", "week", "hour_band", "experiment_group"], how="outer", suffixes=("", "_sql"), indicator=True)
ok = (m._merge == "both").all() and all(np.allclose(m[c], m[c + "_sql"], atol=1e-3) for c in ["orders", "gmv", "net_revenue", "rider_cost", "packaging_cost", "store_cost_alloc", "on_time_orders", "refunded_gmv"])
check("A bundle", "the cube equals an independent DuckDB aggregation of the row-level data in every one of its cells", ok, f"{len(cube)} cells")
rep = pd.read_csv(DATA / "dashboard_repeat.csv"); samples = rep[["week_option", "band_option"]].drop_duplicates()          # EVERY scope the app offers
ok = True
for r in samples.itertuples():
    got = rep[(rep.week_option == r.week_option) & (rep.band_option == r.band_option)]
    wh = where(sorted(cube.city.unique()), r.week_option, r.band_option, ["control", "free_delivery"])
    s = con.execute(f"WITH s AS (SELECT customer_id, count(*) c FROM dv WHERE {wh} GROUP BY 1) SELECT count(*), count(*) FILTER (WHERE c>=2) FROM s").fetchone()
    ok &= (int(got.customers_with_order.sum()), int(got.repeat_customers.sum())) == tuple(map(int, s))
    # city x group cells too: the app adds these up, so each must be right on its own
    sg = con.execute(f"SELECT city, experiment_group, count(*), count(*) FILTER (WHERE c >= 2) FROM (SELECT city, experiment_group, customer_id, count(*) c FROM dv WHERE {wh} GROUP BY ALL) GROUP BY ALL").df()
    mg = got.merge(sg, left_on=["city", "experiment_group"], right_on=["city", "experiment_group"])
    ok &= len(mg) == len(got) == len(sg) and (mg.customers_with_order == mg["count_star()"]).all()
check("A bundle", "repeat-customer counts equal an independent SQL count for EVERY (week, hour-band) scope and city x group cell the app offers", ok, f"{len(samples)} scopes")

# ================================================================ B. KPI reconciliation with Stage 3 / 4
at = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=90).run()
check("B reconciliation", "app starts with no exception and no error message", not at.exception and not at.error, [e.value[:150] for e in at.exception])
mb = pd.read_csv(OUT4 / "margin_buildup.csv").set_index("period"); be = pd.read_csv(OUT4 / "break_even.csv"); exj = json.loads((OUT4 / "experiment.json").read_text())
hl = at.session_state["headline"]; beA = be[(be.scope == "All cities") & be.refund_scenario.str.startswith("A")].iloc[0]
check("B reconciliation", "Executive overview KPIs equal the Stage 4 files (night/day margin, total night result, break-even, lift, free-delivery effect)",
      close(hl["night_margin_per_order"], mb.loc["Night", "contribution_margin_per_order"]) and close(hl["day_margin_per_order"], mb.loc["Day", "contribution_margin_per_order"]) and close(hl["night_total"], mb.loc["Night", "total_contribution_margin"])
      and close(hl["break_even_uplift_pct"], beA.volume_uplift_needed_pct) and close(hl["lift_pct"], pd.read_csv(OUT4 / "experiment_outcomes.csv").set_index("outcome").loc["night_orders", "lift_pct"])
      and close(hl["free_delivery_effect"], exj["financial"]["delta_total"]), f"{hl['night_margin_per_order']:.2f} / {hl['night_total']:,.2f}")
shown = {m_.label: m_.value for m_ in at.metric}
check("B reconciliation", "displayed overview metric text equals the formatted validated values",
      shown["Night margin per order"] == appfmt.inr(mb.loc["Night", "contribution_margin_per_order"], 2) and shown["Total night result (8 weeks)"] == appfmt.inr(mb.loc["Night", "total_contribution_margin"])
      and shown["Volume needed to break even"] == f"+{beA.volume_uplift_needed_pct:.1f}%", f"{shown['Total night result (8 weeks)']}")
bq = {q["question_no"]: q["results"] for q in json.loads((OUT3 / "business_questions.json").read_text())["questions"]}

def set_filters(at, cities, week_label, band_label, group_labels):
    at.radio(key="page").set_value("City & store performance").run()          # the page's widgets only exist after this rerun
    at.multiselect(key="f_city").set_value(cities); at.selectbox(key="f_week").set_value(week_label)
    at.selectbox(key="f_band").set_value(band_label); at.multiselect(key="f_group").set_value(group_labels)
    return at.run()

ALL = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]; BOTH = ["control", "free_delivery"]
GL = {"control": "Control (₹25 night fee)", "free_delivery": "Free delivery (₹0 night fee)"}
WK = {"since_launch": "Since launch (weeks 9-16)", "all": "All 16 weeks"}; WK.update({f"w{w}": [k for k, v in appkpi.week_options().items() if v == f"w{w}"][0] for w in range(1, 17)})
BL = {v: k for k, v in appkpi.BAND_OPTIONS.items()}
at = set_filters(at, ALL, WK["since_launch"], BL["night"], [GL[g] for g in BOTH])
ks = at.session_state["kpi_selected"]
q3, q4, q5, q6, q8, q9 = (bq[i] for i in (3, 4, 5, 6, 8, 9))
night_rows = lambda t, k: [r for r in t["primary"] if r["period"] == k][0]
check("B reconciliation", "default night filter view equals the validated Stage 3 answers (Q3 orders, Q4 AOV, Q5 on-time, Q6 margin, Q8 repeat, Q9 refund rate)",
      ks["orders"] == q3["primary"][0]["night_orders"] and close(ks["aov"], night_rows(q4, "Night")["average_order_value"]) and close(ks["on_time_pct"], night_rows(q5, "Night")["on_time_pct"])
      and close(ks["margin_per_order"], night_rows(q6, "Night")["margin_per_order"], 1e-9) and close(ks["repeat"]["repeat_rate_pct"], q8["primary"][0]["night_repeat_rate_pct"])
      and close(ks["refund_rate_pct"], night_rows(q9, "Night")["refund_rate_pct"], 1e-9), f"{ks['orders']:,} orders, margin/order {ks['margin_per_order']:.4f}")

# ================================================================ C. filter correctness
SCEN = [
    ("default (all, since launch, all hours, both groups)", ALL, "since_launch", "all", BOTH),
    ("Hyderabad only, night, since launch", ["Hyderabad"], "since_launch", "night", BOTH),
    ("Mumbai + Gurugram, day, week 13", ["Mumbai", "Gurugram"], "w13", "day", BOTH),
    ("all cities, week 12, night, free delivery only", ALL, "w12", "night", ["free_delivery"]),
    ("all cities, all 16 weeks, all hours", ALL, "all", "all", BOTH),
    ("pre-launch week 3, daytime", ALL, "w3", "daytime", BOTH),
    ("Bengaluru, late evening, control only, since launch", ["Bengaluru"], "since_launch", "late", ["control"]),
    ("Bengaluru + Hyderabad, week 16, late evening", ["Bengaluru", "Hyderabad"], "w16", "late", BOTH),
    ("Gurugram, week 9 (launch week), night, control", ["Gurugram"], "w9", "night", ["control"]),
    ("week 1, all hours, free delivery only, Mumbai", ["Mumbai"], "w1", "all", ["free_delivery"]),
]
for name, cities, w, b, groups in SCEN:
    at = set_filters(at, cities, WK[w], BL[b], [GL[g] for g in groups]); ks = at.session_state["kpi_selected"]; ref = indep_kpis(cities, w, b, groups)
    ok = ks["orders"] == ref["orders"] and not at.exception and ks["filters"] == dict(cities=cities, week=w, band=b, groups=groups)
    for a in ["gmv", "net_revenue", "contribution_margin"]: ok &= close(ks[a], ref[a], 1e-3)
    for a in ["aov", "margin_per_order", "variable_margin_per_order", "on_time_pct", "refund_rate_pct"]:
        ok &= (ks[a] is None and ref[a] is None) or close(ks[a], ref[a], 1e-6)
    ok &= ks["repeat"]["customers"] == ref["customers"] and ks["repeat"]["repeat_customers"] == ref["repeat_customers"]
    check("C filters", f"app KPIs equal the independent SQL calculation: {name}", ok, f"{ref['orders']:,} orders; repeat {ref['repeat_customers']:,}/{ref['customers']:,}")
    if ref["orders"] > 0:
        mm = {m_.label: m_.value for m_ in at.metric}
        check("C filters", f"  displayed metric text matches ({name})", mm["Delivered orders"] == f"{ref['orders']:,}" and mm["Average order value"] == appfmt.inr(ref["aov"], 2) and mm["Margin per order"] == appfmt.inr(ref["margin_per_order"], 2)
              and mm["On-time %"] == appfmt.pct(ref["on_time_pct"], 2) and mm["Repeat rate"] == appfmt.pct(ref["repeat_rate_pct"], 2), "")
at = set_filters(at, ALL, WK["w3"], BL["night"], [GL[g] for g in BOTH])
check("C filters", "empty scope (night orders before launch): no exception, a clear warning, zero orders, no KPI tiles", not at.exception and len(at.warning) >= 1 and at.session_state["kpi_selected"]["orders"] == 0 and not [m_ for m_ in at.metric if m_.label == "Delivered orders"], at.warning[0].value[:70] if at.warning else "")
at = set_filters(at, [], WK["since_launch"], BL["night"], [GL[g] for g in BOTH])
check("C filters", "no city selected: no exception and a clear warning", not at.exception and len(at.warning) >= 1, "")
# trend chart and city chart react to filters (the figure data come from filtered cube): check via session state of selected scope only; verify filter widgets change the output
at = set_filters(at, ALL, WK["since_launch"], BL["all"], [GL[g] for g in BOTH]); a1 = at.session_state["kpi_selected"]["orders"]
at.selectbox(key="f_band").set_value(BL["night"]).run(); a2 = at.session_state["kpi_selected"]["orders"]
at.multiselect(key="f_city").set_value(["Mumbai"]).run(); a3 = at.session_state["kpi_selected"]["orders"]
check("C filters", "changing one filter at a time changes the result in the expected direction (all > night > night in one city)", a1 > a2 > a3 > 0, f"{a1:,} > {a2:,} > {a3:,}")
# drill-down tab (night service store-nights)
grid = pd.read_parquet(CLEAN / "store_night_costs.parquet"); nights_week = lambda wk: int((grid.week == wk).sum())
for dcity, dweek in [("All cities", "Since launch (weeks 9-16)"), ("Gurugram", "Week 14"), ("Mumbai", "Since launch (weeks 9-16)")]:
    at.radio(key="page").set_value("City & store performance").run(); at.selectbox(key="d_city").set_value(dcity); at.selectbox(key="d_week").set_value(dweek); at.run()
    ds = at.session_state["drill_selected"]
    cities_d = ALL if dcity == "All cities" else [dcity]; wopt = "since_launch" if dweek.startswith("Since") else "w" + dweek.split()[1]
    ref = indep_kpis(cities_d, wopt, "night", BOTH)
    g = grid[grid.city.isin(cities_d)]; g = g if wopt == "since_launch" else g[g.week == int(wopt[1:])]
    var_margin = ref["variable_margin_per_order"] * ref["orders"]
    check("C filters", f"store-night drill-down equals independent calculation: {dcity}, {dweek}", ds["night_orders"] == ref["orders"] and ds["store_nights"] == len(g)
          and close(ds["margin"], var_margin - g.fixed_cost.sum(), 1e-3) and not at.exception, f"{ds['night_orders']:,} orders over {ds['store_nights']} store-nights")
at.selectbox(key="d_store").set_value(at.selectbox(key="d_store").options[0]).run()
check("C filters", "store drill-down (select a store) renders without error", not at.exception, "")

# ================================================================ D. scenario simulator
rd = con.execute(f"SELECT city, hr < 4 AS night, count(*) n, sum(0.22*(gmv-discount)) gm, sum(delivery_fee) fee, sum(rider_cost) rider, sum(packaging_cost) pack, sum(refund_amount) ref, "
                 f"sum(net_revenue - rider_cost - packaging_cost) vm FROM dv WHERE {LAUNCH_SQL} GROUP BY ALL").df()
stn = grid.groupby("city").size()
def indep_sim(cities_on, vol, mode, fee, fixed, rider, k, sub):
    tot_o = tot_vm = tot_fx = shifted = 0.0
    for c in ALL:
        nr = rd[(rd.city == c) & rd.night].iloc[0]; dr = rd[(rd.city == c) & ~rd.night].iloc[0]
        if c in cities_on:
            n = nr.n * (1 + vol / 100); fee_pu = nr.fee / nr.n if mode == "observed" else fee; r_pu = nr.rider / nr.n if rider is None else rider
            vmpu = nr.gm / nr.n + fee_pu - r_pu - nr.pack / nr.n - k * nr.ref / nr.n
            tot_o += n; tot_vm += n * vmpu; tot_fx += stn[c] * fixed
        else:
            shifted += sub / 100 * nr.n * dr.vm / dr.n
    return dict(night_orders=tot_o, night_margin=tot_vm - tot_fx, fixed_cost=tot_fx, shifted=shifted)
base = appsim.build_base(pd.read_csv(DATA / "city_economics.csv"))
rng = np.random.default_rng(11); ok = True
for _ in range(12):
    on = list(rng.choice(ALL, size=int(rng.integers(1, 5)), replace=False)); vol = float(rng.uniform(-50, 120)); mode = str(rng.choice(["observed", "single"])); fee = float(rng.integers(0, 50))
    fixed = float(rng.integers(1000, 3500)); k = float(rng.choice([0, 0.22, 1.0])); sub = float(rng.integers(0, 50)); rider = None if rng.random() < 0.5 else float(rng.uniform(30, 80))
    _, s = appsim.simulate(base, on, vol, mode, fee, fixed, rider, {0: "A", 0.22: "B", 1.0: "C"}[k], sub); ref = indep_sim(on, vol, mode, fee, fixed, rider, k, sub)
    ok &= close(s["night_margin"], ref["night_margin"], 1e-6) and close(s["night_orders"], ref["night_orders"], 1e-6) and close(s["fixed_cost"], ref["fixed_cost"], 1e-6) and close(s["day_margin_from_shifted_orders"], ref["shifted"], 1e-6)
check("D simulator", "simulator function equals an independent re-implementation on 12 random input sets (cities, volume, fee mode, fee, fixed cost, rider cost, refund scenario, substitution)", ok, "")
_, s0 = appsim.simulate(base, ALL, 0.0)
ue = json.loads((OUT4 / "unit_economics.json").read_text())
check("D simulator", "default inputs reproduce the validated observed night result exactly (orders, fixed cost, margin)", int(round(s0["night_orders"])) == ue["night_orders"] and close(s0["fixed_cost"], ue["fixed_total"]) and close(s0["night_margin"], mb.loc["Night", "total_contribution_margin"], 1e-6), f"{s0['night_margin']:,.2f}")
be_change = s0["volume_change_needed_to_break_even_pct"]
_, sb = appsim.simulate(base, ALL, be_change, "observed")
check("D simulator", "property: at the reported break-even volume change the projected night margin is zero", abs(sb["night_margin"]) < 1e-6, f"{be_change:.2f}%")
_, s_hi = appsim.simulate(base, ALL, 30.0); _, s_lo = appsim.simulate(base, ALL, -30.0); _, s_fee = appsim.simulate(base, ALL, 0.0, "single", 40.0); _, s_fee2 = appsim.simulate(base, ALL, 0.0, "single", 30.0)
check("D simulator", "properties: margin rises with volume; a Rs10 higher fee adds exactly orders x Rs10; doubling fixed cost lowers margin by the fixed cost",
      s_hi["night_margin"] > s0["night_margin"] > s_lo["night_margin"] and close(s_fee["night_margin"] - s_fee2["night_margin"], 10.0 * s_fee["night_orders"], 1e-6)
      and close(appsim.simulate(base, ALL, 0.0, fixed_per_store_night=4600.0)[1]["night_margin"], s0["night_margin"] - s0["fixed_cost"], 1e-6), "")
_, s_ex = appsim.simulate(base, ["Bengaluru", "Mumbai"], 0.0, substitution_pct=25.0); t_ex, _ = appsim.simulate(base, ["Bengaluru", "Mumbai"], 0.0, substitution_pct=25.0)
check("D simulator", "stopping night service in a city removes its orders and fixed cost; shifted orders earn the city's day margin",
      close(t_ex[t_ex.city.isin(["Gurugram", "Hyderabad"])].night_orders.sum(), 0.0) and close(t_ex[t_ex.city.isin(["Gurugram", "Hyderabad"])].fixed_cost.sum(), 0.0) and s_ex["day_margin_from_shifted_orders"] > 0, "")
at.radio(key="page").set_value("Scenario simulator").run()
r0 = at.session_state["sim_result"]
check("D simulator", "app simulator page at its defaults shows the validated observed night result", not at.exception and close(r0["summary"]["night_margin"], mb.loc["Night", "total_contribution_margin"], 1e-6), "")
sc = pd.read_csv(OUT4 / "experiment_scenarios.csv"); sca = sc[sc.scope == "All cities"].set_index("scenario")
for key, label, ref_name in [("p_ctl", "Everyone pays ₹25", "All customers on control terms (night fee Rs25)"), ("p_free", "Everyone free (₹0)", "All customers on free night delivery (fee Rs0)")]:
    at.button(key=key).click().run(); r = at.session_state["sim_result"]["summary"]
    check("D simulator", f"preset '{label}' lands within 1.5% of fixed cost of the Stage 4 randomised-arm projection", not at.exception and abs(r["night_margin"] - sca.loc[ref_name, "total_night_margin"]) < 0.015 * ue["fixed_total"],
          f"{r['night_margin']:,.0f} vs {sca.loc[ref_name, 'total_night_margin']:,.0f}")
at.button(key="p_be").click().run(); rb = at.session_state["sim_result"]["summary"]
check("D simulator", "preset 'Break-even volume at ₹25' gives a night margin within ₹5,000 of zero", abs(rb["night_margin"]) < 5000, f"{rb['night_margin']:,.0f}")
at.button(key="p_obs").click().run()
at.multiselect(key="sim_cities").set_value(["Bengaluru", "Mumbai"]).run(); at.slider(key="sim_vol").set_value(12.5).run(); at.slider(key="sim_fixed").set_value(2000).run()
r = at.session_state["sim_result"]["summary"]; ref = indep_sim(["Bengaluru", "Mumbai"], 12.5, "observed", 25.0, 2000.0, None, 0.0, 0.0)
check("D simulator", "driving the real widgets (cities, volume, fixed cost) gives the independent result", not at.exception and close(r["night_margin"], ref["night_margin"], 1e-6), f"{r['night_margin']:,.2f}")
at.multiselect(key="sim_cities").set_value([]).run()
check("D simulator", "no city selected in the simulator: warning, no exception", not at.exception and len(at.warning) >= 1, "")

# ================================================================ E. missing / invalid data
def broken_copy(mutate, resign=True):
    tmp = Path(tempfile.mkdtemp()); shutil.copytree(DATA, tmp / "data"); mutate(tmp / "data")
    if resign:
        m = json.loads((tmp / "data" / "manifest.json").read_text())
        for k in m["files"]:
            if (tmp / "data" / k).exists(): m["files"][k]["sha256"] = sha(tmp / "data" / k)
        (tmp / "data" / "manifest.json").write_text(json.dumps(m))
    return tmp / "data"
def edit_csv(name, fn):
    def run(d):
        df = pd.read_csv(d / name); df = fn(df); df.to_csv(d / name, index=False)
    return run
def inject_text(d): (d / "experiment_design.csv").write_text((d / "experiment_design.csv").read_text() + "x,O0306630,note\n")
BROKEN = [
    ("a required file is missing", lambda d: (d / "dashboard_cube.csv").unlink(), False, "missing"),
    ("the manifest is missing", lambda d: (d / "manifest.json").unlink(), False, "manifest"),
    ("a required column is missing", edit_csv("dashboard_cube.csv", lambda df: df.drop(columns=["gmv"])), True, "missing column"),
    ("missing values in a measure", edit_csv("dashboard_cube.csv", lambda df: df.assign(orders=df.orders.where(df.index != 3))), True, "missing values"),
    ("negative values in a measure", edit_csv("dashboard_cube.csv", lambda df: df.assign(gmv=df.gmv.where(df.index != 3, -5.0))), True, "negative"),
    ("a file changed after the validated build (checksum)", edit_csv("break_even.csv", lambda df: df.assign(night_orders=df.night_orders + 1)), False, "checksum"),
    ("an unknown city", edit_csv("dashboard_cube.csv", lambda df: df.assign(city=df.city.where(df.index != 2, "Pune"))), True, "city"),
    ("a customer id column sneaks in", edit_csv("dashboard_repeat.csv", lambda df: df.assign(customer_id="C000001")), True, "row-level"),
    ("an order id appears in a text field", inject_text, True, "identifier"),
    ("cube disagrees with the validated Stage 4 figure", edit_csv("dashboard_cube.csv", lambda df: df.assign(orders=df.orders.where(~((df.week == 10) & (df.hour_band == "Night 00-03") & (df.city == "Mumbai") & (df.experiment_group == "control")), df.orders + 5))), True, "do not match"),
]
os.environ.pop("ZIPPTO_DASHBOARD_DATA", None)
for name, mutate, resign, expect in BROKEN:
    d = broken_copy(mutate, resign); os.environ["ZIPPTO_DASHBOARD_DATA"] = str(d)
    a = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=60).run()
    msgs = " ".join(e.value for e in a.error) + " " + " ".join(m_.value for m_ in a.markdown if "<style>" not in m_.value)
    check("E invalid data", f"app refuses broken data gracefully: {name}", not a.exception and len(a.error) >= 1 and not a.metric and expect.lower() in msgs.lower(), msgs[:90].strip())
    shutil.rmtree(d.parent, ignore_errors=True)
os.environ.pop("ZIPPTO_DASHBOARD_DATA", None)

# ================================================================ F. privacy and standalone
bad_files = []
for p in DATA.iterdir():
    txt = p.read_text(errors="ignore")
    if ID_RE.search(txt): bad_files.append(p.name + ":id-pattern")
    if p.suffix == ".csv" and FORBIDDEN_COLS & set(pd.read_csv(p, nrows=1).columns): bad_files.append(p.name + ":column")
    if p.suffix == ".json" and any(f'"{c}"' in txt for c in FORBIDDEN_COLS): bad_files.append(p.name + ":json-key")
check("F privacy", "no customer, order, rider or refund identifiers and no row-level columns anywhere in the data bundle (independent scan)", not bad_files, bad_files)
check("F privacy", "bundle contains only CSV/JSON (no Parquet, pickle or raw files); smallest cube cell shows aggregates only", {p.suffix for p in DATA.iterdir()} <= {".csv", ".json"} and cube.orders.min() >= 1, f"{sum(p.stat().st_size for p in DATA.iterdir()) / 1024:.0f} KB in total; smallest cube cell {cube.orders.min()} orders")
src_text = "\n".join(p.read_text() for p in list(APP_DIR.glob("*.py")) + list((APP_DIR / "lib").glob("*.py")))
src_text = re.sub(r"FORBIDDEN_COLUMNS\s*=\s*\{.*?\}", "", src_text, flags=re.S)         # the deny-list itself names the forbidden columns
check("F privacy", "dashboard code never reads raw, Stage 2 or row-level data (no references to data/clean, raw/, parquet, customer_id, order_id)",
      not re.search(r"data/clean|raw/|read_parquet|\.parquet|customer_id|order_id|rider_id|refund_id", src_text), "")
def rendered_text(a):
    parts = []
    for kind in ["markdown", "caption", "title", "header", "subheader", "text", "info", "warning", "error", "success"]:
        parts += [getattr(e, "value", "") for e in a.get(kind)]
    for m_ in a.metric: parts += [m_.label, m_.value, str(m_.delta), str(m_.help)]
    for df in a.dataframe: parts += [df.value.to_csv(), " ".join(df.value.columns)]
    return "\n".join(map(str, parts))
leak, cols_seen = [], set()
at = AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=90).run()
for pg in ["Executive overview", "Unit economics", "Experiment analysis", "City & store performance", "Scenario simulator", "Recommendations", "Data & definitions"]:
    at.radio(key="page").set_value(pg).run()
    if at.exception: leak.append(f"{pg}: exception")
    txt = rendered_text(at)
    if ID_RE.search(txt): leak.append(f"{pg}: identifier in rendered text")
    for df in at.dataframe: cols_seen |= set(df.value.columns)
check("F privacy", "every page renders without exception and no identifier appears in any rendered text or table (7 pages)", not leak and not (FORBIDDEN_COLS & cols_seen), leak or f"{len(cols_seen)} distinct table columns inspected")
tmp = Path(tempfile.mkdtemp()); shutil.copytree(APP_DIR, tmp / "dashboard", ignore=shutil.ignore_patterns("__pycache__", "tests"))
cwd = os.getcwd(); os.chdir(tmp)
solo = AppTest.from_file(str(tmp / "dashboard" / "app.py"), default_timeout=90).run(); okp = not solo.exception and not solo.error and len(solo.metric) == 5
for pg in ["Unit economics", "Experiment analysis", "City & store performance", "Scenario simulator", "Recommendations"]:
    solo.radio(key="page").set_value(pg).run(); okp &= not solo.exception and not solo.error
os.chdir(cwd)
check("F privacy", "the app runs all pages from a copy containing ONLY the dashboard folder (no raw data, no Stage 2 outputs, no outputs/ folder)", okp, "")

# ================================================================ G. real server startup
sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(tmp / "dashboard" / "app.py"), "--server.headless", "true", "--server.port", str(port),
                         "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none"], cwd=str(tmp), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
health, page = "", ""
try:
    for _ in range(60):
        try:
            health = urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=2).read().decode(); break
        except Exception:
            time.sleep(1)
    page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read().decode(errors="ignore") if health else ""
finally:
    proc.terminate()
    try: out_log = proc.communicate(timeout=10)[0]
    except Exception: proc.kill(); out_log = ""
check("G startup", "`streamlit run dashboard/app.py` starts headless from an isolated copy, health endpoint says ok, page is served, no traceback in the server log",
      health.strip() == "ok" and "Streamlit" in page and "Traceback" not in out_log, f"port {port}, health={health.strip()!r}")
shutil.rmtree(tmp, ignore_errors=True)

# ================================================================ H. deployment files and formatting
req = (APP_DIR / "requirements.txt").read_text() if (APP_DIR / "requirements.txt").exists() else ""
cfg = (APP_DIR / ".streamlit" / "config.toml").read_text() if (APP_DIR / ".streamlit" / "config.toml").exists() else ""
gi = (ROOT / ".gitignore").read_text()
check("H deployment", "deployment files: dashboard/requirements.txt (streamlit, pandas, numpy, plotly), .streamlit/config.toml (headless, no usage stats), no secrets, data bundle not git-ignored",
      all(x in req for x in ["streamlit", "pandas", "numpy", "plotly"]) and "headless = true" in cfg and "gatherUsageStats = false" in cfg and not (APP_DIR / ".streamlit" / "secrets.toml").exists()
      and not re.search(r"^\s*(/)?dashboard(/data)?/?\s*$", gi, flags=re.M) and "raw/" in gi and "data/clean/" in gi, "")
vec = [(1234567.5, 0, "₹12,34,568"), (631513.4296, 2, "₹6,31,513.43"), (-21.516, 2, "−₹21.52"), (0, 0, "₹0"), (999, 0, "₹999"), (1000, 0, "₹1,000"), (2060800, 0, "₹20,60,800"), (100000, 0, "₹1,00,000"), (12345678.9, 0, "₹1,23,45,679")]
check("H formatting", "Indian rupee formatting: 9 test vectors (lakh/crore grouping, negatives, zero)", all(appfmt.inr(x, d) == e for x, d, e in vec), "")
check("H formatting", "compact and percent formatting; parser round-trips the formatted text", appfmt.inr_compact(-631513.43) == "−₹6.32 lakh" and appfmt.inr_compact(18827810.3) == "₹1.88 crore" and appfmt.pct(14.8456, 2, True) == "+14.85%"
      and close(appfmt.parse_number(appfmt.inr(-631513.43, 2)), -631513.43) and close(appfmt.parse_number(appfmt.pct(80.3123, 2)), 80.31), "")
write_log()
print(f"\nALL {len(checks)} DASHBOARD CHECKS PASSED")
