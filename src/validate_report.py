"""
validate_report.py -- Stage 6: independent checks of the CFO memo and the analytical report.

WHAT IS CHECKED
    A structure   memo is exactly one PDF page and has every required element; report has every required section, all 12
                  answers, the break-even section with its four distinct measures; memo is embedded verbatim in the report
    B numbers     ~40 headline figures are RECOMPUTED FROM THE RAW CSV FILES with code written here (own timestamp conversion,
                  dedup, margin, statistics, own Indian-rupee formatter) and compared with the registered value AND with the
                  text printed in the documents (so rounding/presentation is checked too)
    C stray numbers  every money / percentage / decimal number in the memo must come from the registry of validated figures
    D consistency the PDFs contain the same figures as the markdown; the city actions follow the confidence-interval rule
    E wording     no overclaiming language ("proves", "guarantees", "caused"), no recommendation to expand, evidence labels and
                  statistical caveats are present
    F determinism rebuilding the documents gives identical markdown and claims
RUN      python src/validate_report.py
ENV      ZIPPTO_REPORT_ROOT   validate a different copy of docs/ reports/ outputs/report_claims.json (used by the mutation test)
OUTPUT   a "Stage 6" block in VALIDATION_LOG.md (real run only). Exit code 1 on the first failure.
"""
import hashlib
import json
from collections import Counter
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pdfplumber
import statsmodels.api as sm
from pypdf import PdfReader
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DOC = Path(os.environ.get("ZIPPTO_REPORT_ROOT", ROOT)); REAL = DOC == ROOT
LOG = ROOT / "VALIDATION_LOG.md"; BEGIN, END = "<!-- STAGE6:BEGIN -->", "<!-- STAGE6:END -->"
checks = []

def write_log():
    if not REAL:
        return
    rows = ["| # | area | check | result | detail |", "|---|---|---|---|---|"] + [f"| {i} | {a} | {n} | **{s}** | {d.replace('|', '/')} |" for i, (a, n, s, d) in enumerate(checks, 1)]
    block = f"{BEGIN}\n## Stage 6 validation (src/validate_report.py)\n\nChecks: {len(checks)}; passed: {sum(c[2] == 'PASS' for c in checks)}\n\n" + "\n".join(rows) + f"\n{END}"
    t = LOG.read_text(); t = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda m: block, t, flags=re.S) if BEGIN in t else t.rstrip() + "\n\n" + block + "\n"
    LOG.write_text(t)

def check(area, name, ok, detail=""):
    checks.append((area, name, "PASS" if bool(ok) else "FAIL", str(detail)[:230]))
    print(("PASS " if ok else "FAIL ") + f"[{area}] {name} {str(detail)[:200]}", flush=True)
    if not ok:
        write_log(); sys.exit(f"REPORT VALIDATION FAILED: [{area}] {name} {str(detail)[:200]}")

# ================================================================ load documents
P = lambda *a: DOC.joinpath(*a)
need = [P("docs", "15_cfo_executive_memo.md"), P("docs", "16_cfo_analytical_report.md"), P("reports", "CFO_Executive_Memo.pdf"), P("reports", "CFO_Analytical_Report.pdf"), P("outputs", "report_claims.json")]
check("A structure", "all five deliverable files exist (memo md/pdf, report md/pdf, claims registry)", all(p.exists() for p in need), [p.name for p in need if not p.exists()])
memo, report = need[0].read_text(), need[1].read_text()
reg = json.loads(need[4].read_text()); claims = {c["key"]: c for c in reg["claims"]}
norm = lambda t: re.sub(r"\s+", " ", t.replace("\u2212", "-").replace("\u2013", "-"))
def pdf_text(path):
    with pdfplumber.open(path) as pdf: return norm(" ".join((pg.extract_text() or "") for pg in pdf.pages)), len(pdf.pages)
memo_pdf, memo_pages = pdf_text(need[2]); rep_pdf, rep_pages = pdf_text(need[3])

# ================================================================ A. structure
check("A structure", "memo PDF is exactly one page", memo_pages == 1, f"{memo_pages} page(s)")
check("A structure", "report PDF has a realistic length (5 to 14 pages) and starts with the memo", 5 <= rep_pages <= 14 and "Night Owl" in rep_pdf[:400], f"{rep_pages} pages")
elements = {"recommendation": r"Recommendation: CHANGE", "financial performance": r"Where Night Owl stands", "free delivery": r"Free delivery \[Estimate", "city recommendations": r"Cities \[Projection", "statistical uncertainty": r"How sure are we",
            "risks and limitations": r"what do we not know", "30-day actions": r"30 days", "60-day actions": r"60 days", "90-day actions": r"90 days", "decision requested": r"Decision requested", "executive summary line": r"do not expand it"}
miss = [k for k, rx in elements.items() if not re.search(rx, memo)]
check("A structure", "memo contains every required element (recommendation, performance, free delivery, cities, uncertainty, risks, 30/60/90, decision)", not miss, miss)
sections = ["1. Business problem and objectives", "2. Data and cleaning methodology", "3. Answers to the 12 business questions", "4. Unit economics and margin formula", "5. City profitability and the fixed-cost burden", "6. Break-even analysis",
            "7. Refund sensitivity", "8. The free-delivery experiment", "9. Statistical integrity", "10. Limitations and alternative explanations", "11. Recommendations", "12. Reproducibility, validation and AI judgment", "Part A: Executive memo"]
miss = [s for s in sections if s not in report]
check("A structure", "report contains all 13 required sections", not miss, miss)
rows = re.findall(r"^\| (\d+) \| .*? \| .+? \|", report.split("## 3.")[1].split("## 4.")[0], flags=re.M)
check("A structure", "report answers all 12 business questions (rows 1 to 12 in order)", rows == [str(i) for i in range(1, 13)], rows)
body = memo.split("\n", 1)[1].strip()
check("A structure", "the memo text is embedded verbatim in the report (Part A)", norm(body) in norm(report), "")
be4 = ["Night volume needed, today's mix", "if every customer paid the ₹25 night fee", "Extra orders free delivery needed to repay", "Largest per-order waiver"]
check("A structure", "break-even section keeps four distinct measures with their denominators", all(x in report for x in be4) and report.count("Denominator and meaning") == 1, "")

# ================================================================ independent recomputation from RAW
SRC = ROOT   # source data always from the real project
cost = json.loads((SRC / "raw" / "cost_sheet.json").read_text()); FIX, PACK, GM = cost["night_store_cost_per_store_per_night_inr"], cost["packaging_cost_per_order"], cost["gross_margin_on_goods"]
o = pd.read_csv(SRC / "raw" / "orders.csv", dtype=str, keep_default_na=False)
stores = pd.read_csv(SRC / "raw" / "stores.csv", dtype=str).set_index("store_id"); asg = pd.read_csv(SRC / "raw" / "experiment_assignment.csv", dtype=str)
cus = pd.read_csv(SRC / "raw" / "customers.csv", dtype=str).set_index("customer_id"); rider = pd.read_csv(SRC / "raw" / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
z = o.created_at.str.endswith("Z")
o["ist"] = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z")) + pd.to_timedelta(z.astype(int) * 330, unit="m")
d0 = o.sort_values("order_id", kind="stable").drop_duplicates("order_id"); d0 = d0[d0.is_test == "False"].copy()
for c in ["gmv", "discount", "delivery_fee", "promised_minutes"]: d0[c] = pd.to_numeric(d0[c])
d0["delivered_minutes"] = pd.to_numeric(d0.delivered_minutes.replace("", np.nan)); d0["city"] = d0.store_id.map(stores.city)
deliv = d0[d0.status == "DELIVERED"].copy()
deliv["refund"] = deliv.order_id.map(d0[d0.status == "REFUNDED"].assign(orig=lambda x: x.order_id.str[:-2]).set_index("orig").gmv.mul(-1)).fillna(0.0)
deliv["hour"] = deliv.ist.dt.hour; deliv["netrev"] = GM * (deliv.gmv - deliv.discount) + deliv.delivery_fee
deliv["vm"] = deliv.netrev - deliv.hour.map(rider) - PACK
LAUNCH = pd.Timestamp("2026-09-28"); since = deliv[deliv.ist >= LAUNCH].copy(); since["night"] = since.hour < 4; since["expw"] = (since.ist.dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7 + 1 - 8
night, day = since[since.night], since[~since.night]
nstores = stores[stores.night_enabled == "True"]; NS = len(nstores) * 56; FIXED = NS * FIX
cid = asg.customer_id.tolist(); grp = asg.set_index("customer_id").experiment_group; tr = (grp.loc[cid] == "free_delivery").to_numpy(); nf, nc_ = int(tr.sum()), int((~tr).sum())
ct = lambda df: df.groupby("customer_id").size().reindex(cid).fillna(0).to_numpy(float); cs_ = lambda df, c: df.groupby("customer_id")[c].sum().reindex(cid).fillna(0).to_numpy(float)
y_n, y_vm, y_day = ct(night), cs_(night, "vm"), ct(day); y_ref = cs_(night, "refund")
wkm = np.column_stack([ct(night[night.expw == w]) for w in range(1, 9)])
Nf, Nc = y_n[tr].sum(), y_n[~tr].sum(); rf, rc = Nf / nf, Nc / nc_; vc, vf = y_vm[~tr].sum() / Nc, y_vm[tr].sum() / Nf
def welch(x, y):
    n1, n0 = len(x), len(y); v1, v0 = x.var(ddof=1) / n1, y.var(ddof=1) / n0; se = (v1 + v0) ** .5; df = (v1 + v0) ** 2 / (v1 ** 2 / (n1 - 1) + v0 ** 2 / (n0 - 1)); h = stats.t.ppf(.975, df) * se
    return x.mean() - y.mean(), x.mean() - y.mean() - h, x.mean() - y.mean() + h
lift = 100 * (rf / rc - 1); se_log = np.sqrt(y_n[tr].var(ddof=1) / (nf * y_n[tr].mean() ** 2) + y_n[~tr].var(ddof=1) / (nc_ * y_n[~tr].mean() ** 2))
half = lambda a, b: 100 * (wkm[tr, a:b].sum() / nf) / (wkm[~tr, a:b].sum() / nc_) - 100
dnet, lo_net, hi_net = welch(y_vm[tr], y_vm[~tr]); dnet, lo_net, hi_net = nf * dnet, nf * lo_net, nf * hi_net
L_all, L_h2 = lift / 100, half(4, 8) / 100
pre = deliv[deliv.ist < LAUNCH]; anyp = (pre.groupby("customer_id").size().reindex(cid).fillna(0) > 0).to_numpy()
cv = pd.DataFrame(index=cid); cv["a"] = anyp.astype(float); cv["n"] = pre.groupby("customer_id").size().reindex(cid).fillna(0); cv["r"] = pre[pre.ist >= LAUNCH - pd.Timedelta(days=28)].groupby("customer_id").size().reindex(cid).fillna(0)
cv["g"] = np.log1p(pre.groupby("customer_id").gmv.sum().reindex(cid).fillna(0)); cv["t"] = (LAUNCH - pd.to_datetime(cus.signup_date.reindex(cid))).dt.days.to_numpy()
Xs = sm.add_constant(pd.concat([pd.Series(tr.astype(float), index=cid, name="T"), cv - cv.mean(), (pd.get_dummies(cus.city.reindex(cid), drop_first=True).astype(float).pipe(lambda x: x - x.mean()))], axis=1))
adj_change = 100 * (sm.OLS(y_n, Xs.to_numpy()).fit(cov_type="HC3").params[1] / (y_n[tr].mean() - y_n[~tr].mean()) - 1)
x1, x0 = int((y_n[tr] > 0).sum()), int((y_n[~tr] > 0).sum())
canc = d0[(d0.status == "CANCELLED") & (d0.ist >= LAUNCH) & (d0.ist.dt.hour < 4)].groupby("customer_id").size().reindex(cid).fillna(0).to_numpy(float)
sn = night.groupby(["store_id", night.ist.dt.normalize()]).vm.sum(); prof = int((sn > FIX).sum())
cty = cus.city.reindex(cid).to_numpy(); CITIES = sorted(set(cty)); city_stores = nstores.groupby("city").size()
def city_ctl(c):
    m = (cty == c); fx = city_stores[c] * 56 * FIX; vm_c = y_vm[m & ~tr]; n_c = y_n[m & ~tr]
    return dict(margin=vm_c.mean() * m.sum() - fx, osn=n_c.mean() * m.sum() / (city_stores[c] * 56), need=FIX / (vm_c.sum() / n_c.sum()))
cc = {c: city_ctl(c) for c in CITIES}; vm_obs = night.vm.sum()
wk_eff = lambda w: nf * (welch(cs_(night[night.expw == w], "vm")[tr], cs_(night[night.expw == w], "vm")[~tr])[0])
fees = night.assign(tr=night.customer_id.map(grp) == "free_delivery").groupby("tr").delivery_fee.unique().apply(sorted)
FEE = float(fees[False][0]); assert fees[False] == [FEE] and fees[True] == [0.0]

def inr(x, d=0):       # independent Indian-rupee formatter (different code from the dashboard's)
    s = f"{abs(x):.{d}f}"; w, _, f = s.partition("."); head, tail = w[:-3], w[-3:]
    if head:
        g = []
        while len(head) > 2: g.insert(0, head[-2:]); head = head[:-2]
        if head: g.insert(0, head)
        w = ",".join(g) + "," + tail
    return ("−" if x < 0 and float(s) != 0 else "") + "₹" + w + ("." + f if f else "")
sg = lambda x, d: ("+" if x > 0 else "−" if x < 0 else "") + f"{abs(x):.{d}f}%"
pc = lambda x, d: f"{x:.{d}f}%"
EXP = {
    "night_margin_per_order": ((vm_obs - FIXED) / len(night), lambda v: inr(v, 2)), "day_margin_per_order": (day.vm.mean(), lambda v: inr(v, 2)), "night_total_margin": (vm_obs - FIXED, inr), "fixed_total": (FIXED, inr),
    "night_vm_per_order": (vm_obs / len(night), lambda v: inr(v, 2)), "day_vm_per_order": (day.vm.mean(), lambda v: inr(v, 2)), "fixed_per_night_order": (FIXED / len(night), lambda v: inr(v, 2)),
    "fixed_pct_night_net_revenue": (100 * FIXED / night.netrev.sum(), lambda v: pc(v, 1)), "night_orders": (len(night), lambda v: f"{int(v):,}"), "day_orders": (len(day), lambda v: f"{int(v):,}"),
    "delivered_orders_16wk": (len(deliv), lambda v: f"{int(v):,}"), "profitable_store_nights_pct": (100 * prof / NS, lambda v: pc(v, 1)), "assigned_customers": (len(cid), lambda v: f"{int(v):,}"),
    "lift_pct": (lift, lambda v: sg(v, 2)), "lift_ci_low": (100 * (np.exp(np.log(1 + lift / 100) - 1.96 * se_log) - 1), lambda v: pc(v, 1)), "lift_ci_high": (100 * (np.exp(np.log(1 + lift / 100) + 1.96 * se_log) - 1), lambda v: pc(v, 1)),
    "lift_h1_pct": (half(0, 4), lambda v: sg(v, 1)), "lift_h2_pct": (half(4, 8), lambda v: sg(v, 1)), "week1_lift_pct": (100 * (wkm[tr, 0].mean() / wkm[~tr, 0].mean() - 1), lambda v: sg(v, 1)),
    "week8_lift_pct": (100 * (wkm[tr, 7].mean() / wkm[~tr, 7].mean() - 1), lambda v: sg(v, 1)), "waived_fees": (FEE * Nf, inr), "volume_effect": (nf * (rf - rc) * vc, inr), "other_effect": (nf * rf * (vf - vc) + FEE * Nf, inr),
    "net_effect_night_margin": (dnet, inr), "net_effect_ci_low": (lo_net, inr), "net_effect_ci_high": (hi_net, inr), "breakeven_lift_pct": (100 * (vc / vf - 1), lambda v: pc(v, 1)),
    "breakeven_volume_observed_pct": (100 * (FIXED / vm_obs - 1), lambda v: sg(v, 1)), "breakeven_osn_observed": (FIX / (vm_obs / len(night)), lambda v: f"{v:.1f}"), "observed_osn": (len(night) / NS, lambda v: f"{v:.1f}"),
    "breakeven_osn_control": (FIX / vc, lambda v: f"{v:.1f}"), "control_osn": (y_n[~tr].mean() * len(cid) / NS, lambda v: f"{v:.1f}"), "control_terms_margin": (y_vm[~tr].mean() * len(cid) - FIXED, inr),
    "breakeven_volume_control_pct": (100 * (FIX / vc / (y_n[~tr].mean() * len(cid) / NS) - 1), lambda v: sg(v, 1)), "max_waiver_overall": (vc * L_all / (1 + L_all), lambda v: inr(v, 2)), "max_waiver_h2": (vc * L_h2 / (1 + L_h2), lambda v: inr(v, 2)),
    "adjusted_change_pct": (adj_change, lambda v: sg(v, 1)), "baseline_gap_pp": (100 * (anyp[tr].mean() - anyp[~tr].mean()), lambda v: f"{v:.2f} percentage points"),
    "night_aov": (night.gmv.mean(), lambda v: inr(v, 2)), "day_aov": (day.gmv.mean(), lambda v: inr(v, 2)), "conversion_lift_pct": (100 * ((x1 / nf) / (x0 / nc_) - 1), lambda v: sg(v, 1)),
    "cancel_night_free": (canc[tr].mean(), lambda v: f"{v:.4f}"), "cancel_night_control": (canc[~tr].mean(), lambda v: f"{v:.4f}"),
    "scenario_B_effect": (nf * ((y_vm - 0.22 * y_ref)[tr].mean() - (y_vm - 0.22 * y_ref)[~tr].mean()), inr), "scenario_C_effect": (nf * ((y_vm - y_ref)[tr].mean() - (y_vm - y_ref)[~tr].mean()), inr),
    "restricted_cities_loss": (-(cc["Gurugram"]["margin"] + cc["Hyderabad"]["margin"]), inr), "continued_cities_margin": (cc["Bengaluru"]["margin"] + cc["Mumbai"]["margin"], inr),
    "store_night_cost": (FIX, lambda v: f"₹{v:,.0f}"), "fee_control": (FEE, lambda v: f"₹{v:.0f}"), "fee_free": (0.0, lambda v: "₹0"), "packaging": (PACK, lambda v: f"₹{v:.0f}"),
    "rider_night": (night.hour.map(rider).mean(), lambda v: f"₹{v:.0f}"), "rider_day": (day.hour.map(rider).mean(), lambda v: f"₹{v:.2f}"),
}
for c in CITIES:
    EXP[f"city_margin_{c}"] = (cc[c]["margin"], inr); EXP[f"city_osn_{c}"] = (cc[c]["osn"], lambda v: f"{v:.1f}"); EXP[f"city_need_{c}"] = (cc[c]["need"], lambda v: f"{v:.1f}")
    nc2 = night[night.city == c]; EXP[f"city_obs_margin_per_order_{c}"] = ((nc2.vm.sum() - city_stores[c] * 56 * FIX) / len(nc2), lambda v: inr(v, 2))
EXP["profitable_store_nights"] = (prof, lambda v: f"{int(v)} of {NS}")

check("B numbers", f"the registry covers every independently recomputed figure ({len(EXP)} of them) and nothing registered is unchecked or missing", set(EXP) <= set(claims), sorted(set(EXP) - set(claims)))
bad = []
for k, (v, f) in EXP.items():
    c = claims[k]
    if not np.isclose(c["value"], v, rtol=1e-7, atol=1e-6) or c["text"] != f(v): bad.append((k, c["value"], round(float(v), 6), c["text"], f(v)))
check("B numbers", "every registered figure equals the raw-data recomputation AND its printed text equals the independently formatted value (incl. rounding)", not bad, bad[:2])
unregistered = sorted(set(claims) - set(EXP) - {f"city_uplift_{c}" for c in CITIES})
check("B numbers", "figures outside the recomputation list are only per-city uplift cells (checked next)", not unregistered, unregistered)
okc = all(np.isclose(claims[f"city_uplift_{c}"]["value"], 100 * (cc[c]["need"] / cc[c]["osn"] - 1), rtol=1e-7) for c in CITIES)
check("B numbers", "per-city volume change needed equals the independent calculation", okc, "")
for k, c in claims.items():
    pass
in_memo_ok = all((c["text"] in memo) == c["in_memo"] and (c["text"] in report) == c["in_report"] for c in claims.values())
check("D consistency", "the registry's in-memo / in-report flags agree with the documents (a figure cannot silently disappear or change)", in_memo_ok, "")
partb = report.split("# Part B")[1]
check("D consistency", "every figure that was printed in Part B (the detailed analysis) at build time is still printed there", all((c["text"] in partb) == c["in_part_b"] for c in claims.values()), [c["key"] for c in claims.values() if (c["text"] in partb) != c["in_part_b"]][:3])
memo_used = [c for c in claims.values() if c["in_memo"]]
check("D consistency", "memo PDF contains every figure the memo markdown uses, in the same text", all(norm(c["text"]) in memo_pdf for c in memo_used), [c["key"] for c in memo_used if norm(c["text"]) not in memo_pdf][:3])
rep_used = [c for c in claims.values() if c["in_report"]]
check("D consistency", "report PDF contains every registered figure the report markdown uses", all(norm(c["text"]) in rep_pdf for c in rep_used), [c["key"] for c in rep_used if norm(c["text"]) not in rep_pdf][:3])
check("D consistency", "memo PDF text matches the memo markdown (numbers and headings)", all(norm(t) in memo_pdf for t in re.findall(r"\*\*(\d\. [^*]+?)\*\*", memo)[:1]) and set(re.findall(r"[₹−]?\d[\d,]*\.?\d*%?", norm(memo))) <= set(re.findall(r"[₹−]?\d[\d,]*\.?\d*%?", memo_pdf)) | {""}, "")

def meaningful(text):
    t = norm(re.sub(r"page \d+|Zippto Night Owl \| CFO [a-z ]+", " ", re.sub(r"[*`|#]", " ", text)))
    return Counter(x.lstrip("-").lstrip("−") for x in re.findall(r"[−-]?₹?\d(?:[\d,]*\d)?(?:\.\d+)?%?", t) if re.search(r"[₹%.,]", x))
for name, md_, pdf_ in [("memo", memo, memo_pdf), ("report", report, rep_pdf)]:
    a, b = meaningful(md_), meaningful(pdf_); diff = (a - b) + (b - a)
    check("D consistency", f"the {name} PDF and the {name} markdown contain exactly the same money, percentage and decimal numbers (counted occurrence by occurrence)", not diff, dict(list(diff.items())[:4]))
# ---- C stray numbers in the memo
allowed = set()
tok = re.compile(r"[−-]?₹?\d(?:[\d,]*\d)?(?:\.\d+)?%?")
for c in claims.values():
    if c["in_memo"]:
        allowed |= {t.lstrip("−-").replace("₹", "") for t in tok.findall(c["text"])}
allowed |= {"95%"}          # the confidence level itself is structural, not a result
stray = []
for t in tok.findall(memo):
    core = t.lstrip("−-").replace("₹", "")
    if ("₹" in t or "%" in t or "." in core or "," in core) and core not in allowed and core.rstrip("%") not in {a.rstrip("%") for a in allowed}:
        stray.append(t)
check("C stray numbers", "every money, percentage, decimal or comma-grouped number in the memo comes from a registered, independently verified figure", not stray, sorted(set(stray))[:5])

# ---- city actions follow the CI rule (recomputed here from the experiment scenarios file)
scen = pd.read_csv(ROOT / "outputs" / "stage4" / "experiment_scenarios.csv"); ctl = scen[scen.scenario.str.contains("control terms") & (scen.scope != "All cities")].set_index("scope")
rule = {c: ("Continue and optimise" if ctl.loc[c, "margin_ci_low"] > 0 else "Restrict or pause pending a pilot" if ctl.loc[c, "margin_ci_high"] < 0 else "Continue and monitor") for c in CITIES}
cells = {m.group(1): m.group(2) for m in re.finditer(r"^\| (Bengaluru|Gurugram|Hyderabad|Mumbai) \|.*\| ([^|]+) \|$", memo, flags=re.M)}
check("D consistency", "memo city actions equal the rule applied to the Stage 4 confidence intervals (lower bound > 0 continue; upper bound < 0 restrict; else monitor)", cells == rule and reg["city_actions"] == rule, cells)
check("D consistency", "memo city table cells equal the independent recomputation", all(f"| {c} | {cc[c]['osn']:.1f} | {cc[c]['need']:.1f} | {inr(cc[c]['margin'])} |" in memo for c in CITIES), "")

# ---- the 12 answers printed in the report, recomputed from the raw files
ans = norm(report.split("## 3. Answers to the 12 business questions")[1].split("## 4.")[0]).replace("**", "")
f0 = lambda v: f"{int(round(v)):,}"
net_city = (since.groupby("city").gmv.sum() - since.groupby("city").refund.sum()).sort_values(ascending=False)
rank_txt = "; ".join(f"{i}. {c} {inr(v)}" for i, (c, v) in enumerate(net_city.items(), 1))
cust_n = since[since.night].groupby("customer_id").size(); n1c, n2c = len(cust_n), int((cust_n >= 2).sum())
rate_any = since[since.customer_id.isin(cust_n.index)].groupby("customer_id").size(); any2 = 100 * (rate_any >= 2).mean()
ref_by = lambda m: 100 * since[m].refund.sum() / since[m].gmv.sum()
dup_rows = len(o) - o.order_id.nunique(); exact_dups = int(o.duplicated().sum()); dg = o[o.order_id.duplicated(keep=False)]
night_margin_city = {c: (night[night.city == c].vm.sum() - city_stores[c] * 56 * FIX) / len(night[night.city == c]) for c in CITIES}; rank7 = sorted(night_margin_city.items(), key=lambda kv: kv[1])
ot = lambda m: 100 * (since[m].delivered_minutes <= since[m].promised_minutes).mean(); strict = lambda m: 100 * (since[m].delivered_minutes < since[m].promised_minutes).mean()
want = [f0(len(deliv)) + " orders", rank_txt, pc(100 * len(night) / len(since), 2) + f" ({f0(len(night))} of {f0(len(since))})", f"Night {inr(night.gmv.mean(), 2)}; day {inr(day.gmv.mean(), 2)}",
        f"Night {pc(ot(since.night), 2)}; day {pc(ot(~since.night), 2)}", f"strictly-faster reading: night {pc(strict(since.night), 2)}, day {pc(strict(~since.night), 2)}",
        f"Night {inr((vm_obs - FIXED) / len(night), 2)}; day {inr(day.vm.mean(), 2)}", f"Totals {inr(vm_obs - FIXED)} and {inr(day.vm.sum())}",
        f"{rank7[0][0]} ({inr(rank7[0][1], 2)}). Then " + ", ".join(f"{c} {inr(v, 2)}" for c, v in rank7[1:]),
        f"{pc(100 * n2c / n1c, 2)} ({f0(n2c)} of {f0(n1c)} night customers)", f"night customers {pc(any2, 2)}", f"Night {pc(ref_by(since.night), 2)}; day {pc(ref_by(~since.night), 2)}",
        f"{f0(dup_rows)} excess rows", f"{f0(exact_dups)} exact copies and {f0(dup_rows - exact_dups)} re-stamped copies", f"({f0(dup_rows - int(dg[dg.is_test == 'True'].order_id.nunique()))} without the test rows)",
        f"{f0(int(z.sum()))} raw rows", f"Free delivery {rf:.4f} vs control {rc:.4f}; lift {sg(lift, 2)}", f"All {f0(len(cid))} assigned customers"]
missing_ans = [w for w in want if w not in ans]
check("B numbers", "all 12 printed business answers equal an independent recomputation from the raw files (orders, city ranking, shares, AOV, on-time, margins, repeat, refunds, duplicates, UTC rows, experiment rates and lift)", not missing_ans, missing_ans[:2])

# ================================================================ E wording
allt = memo + "\n" + report
over = re.findall(r"\b(proves?|proven|guarantee[sd]?|definitely|undoubtedly|certainly|caused|will (?:increase|boost|generate|grow))\b", allt, flags=re.I)
check("E wording", "no overclaiming language (proves, guarantees, caused, definitely, 'will increase' ...)", not over, over[:3])
check("E wording", "memo recommends CHANGE, says do not expand, and does not recommend expansion anywhere", "CHANGE the programme" in memo and "do not expand it" in memo and not re.search(r"\b(recommend|propose|approve)[^.]*\bexpand(ing)? (night|the programme|to)", allt, flags=re.I) and "**Do not expand** night delivery" in report, "")
labels = ["[Observed", "[Estimate", "[Projection", "[Proposed"]
check("E wording", "evidence labels [Observed] [Estimate] [Projection] [Proposed] are used in memo and report", all(l in memo for l in labels) and all(l in report for l in labels), "")
need_phrases = ["Intention-to-treat", "All 42,000 assigned customers stay", "baseline", "95% CI", "Significance is not profit", "Fading", "exploratory", "does not establish", "Holm", "pull-forward", "Projections", "not a forecast"]
check("E wording", "report states the statistical caveats (ITT, zero-order customers kept, baseline imbalance, CIs, significance vs profit, fading, exploratory subgroups, causal limits, projections)", all(p.lower() in report.lower() for p in need_phrases), [p for p in need_phrases if p.lower() not in report.lower()])
check("E wording", "memo states what is unknown (habits, other fee levels, avoidable store cost) and that city results are projections and subgroup results exploratory", all(p in memo for p in ["lasting habits", "other fee levels", "avoidable", "projections", "exploratory"]), "")
check("E wording", "the memo labels projections as projections and never presents the city table as observed", "Cities [Projection" in memo and "[Observed, 28 Sep" in memo, "")

# ================================================================ F determinism (real run only)
if REAL:
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in [need[0], need[1], need[4]]}
    r = subprocess.run([sys.executable, str(ROOT / "src" / "build_report.py")], capture_output=True, text=True, cwd=str(ROOT))
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
    check("F determinism", "rebuilding the documents from the validated outputs reproduces the memo, report and claims exactly", r.returncode == 0 and before == after, r.stderr[-150:])
write_log()
print(f"\nALL {len(checks)} REPORT CHECKS PASSED")
