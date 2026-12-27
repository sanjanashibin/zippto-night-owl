"""
test_dashboard_checks.py -- proves the dashboard validation (src/validate_dashboard.py) can FAIL.
For each mutation: copy dashboard/ to a temp folder, break ONE thing (code or data), run the validator against the copy
(ZIPPTO_DASHBOARD_APP_DIR, ZIPPTO_NO_LOG=1 so the real log is untouched) and require a non-zero exit code.
The unbroken copy must pass.   RUN: python src/test_dashboard_checks.py           (all, ~7 minutes)
                                    python src/test_dashboard_checks.py 0:6       (a slice)
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "dashboard"

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def code(rel, old, new):
    def run(d):
        p = d / rel; t = p.read_text(); assert old in t, f"mutation target not found in {rel}: {old[:50]}"; p.write_text(t.replace(old, new, 1))
    return run
def data(name, fn):
    def run(d):
        p = d / "data" / name; df = pd.read_csv(p); fn(df).to_csv(p, index=False)
        m = json.loads((d / "data" / "manifest.json").read_text())
        for k in m["files"]: m["files"][k]["sha256"] = sha(d / "data" / k)       # re-sign so only the validator's content checks can catch it
        (d / "data" / "manifest.json").write_text(json.dumps(m))
    return run
def bump_cube(df):
    df = df.copy(); df.loc[df.index[40], "orders"] += 5; return df
def bump_repeat(df):
    df = df.copy(); i = df.index[(df.week_option == "w14") & (df.band_option == "late")][0]; df.loc[i, "repeat_customers"] = max(0, df.loc[i, "repeat_customers"] - 1); return df
def bump_stage4(df):
    df = df.copy(); df["total_night_margin"] = df["total_night_margin"].astype(float); df.loc[df.index[0], "total_night_margin"] *= 1.001; return df

MUTATIONS = [
    ("on-time % uses the wrong denominator (kpi.py)", code("lib/kpi.py", 'on_time_pct=div(100 * s["on_time_orders"], o)', 'on_time_pct=div(100 * s["on_time_orders"], o + 1)')),
    ("the experiment-group filter is ignored (kpi.py)", code("lib/kpi.py", "m = cube.city.isin(list(cities)) & cube.experiment_group.isin(list(groups))", "m = cube.city.isin(list(cities))")),
    ("repeat rate always uses the 'all weeks' scope (kpi.py)", code("lib/kpi.py", "(rep.week_option == week_opt)", '(rep.week_option == "all")')),
    ("fixed cost understated by 10% in the simulator (sim.py)", code("lib/sim.py", "fixed = r.store_nights * fixed_per_store_night", "fixed = r.store_nights * fixed_per_store_night * 0.9")),
    ("refund drag halved in the simulator (sim.py)", code("lib/sim.py", "- k * r.refund_pu", "- k * r.refund_pu * 0.5")),
    ("Indian rupee grouping broken (fmt.py)", code("lib/fmt.py", r'(\d{2})+$', r'(\d{3})+$')),
    ("drill-down ignores the week filter (app.py)", code("app.py", 'if dweek.startswith("Week"): sn = sn[sn.week == int(dweek.split()[1])]', 'if dweek.startswith("Week"): sn = sn')),
    ("overview shows the day margin as the night margin (app.py)", code("app.py", 'c[0].metric("Night margin per order", fmt.inr(NIGHT_R.contribution_margin_per_order, 2)', 'c[0].metric("Night margin per order", fmt.inr(DAY_R.contribution_margin_per_order, 2)')),
    ("'Everyone pays 25' preset uses a fee of 0 (app.py)", code("app.py", "preset(100 * (ctl_o / obs_orders - 1), single_label, 25)", "preset(100 * (ctl_o / obs_orders - 1), single_label, 0)")),
    ("checksum verification disabled (data.py)", code("lib/data.py", 'elif _sha(p) != meta.get("sha256"):', "elif False:")),
    ("row-level column deny-list weakened (data.py)", code("lib/data.py", 'FORBIDDEN_COLUMNS = {"customer_id", "order_id"', 'FORBIDDEN_COLUMNS = {"zzz", "order_id"')),
    ("a syntax error in the app (app.py)", code("app.py", "problems, B = get_bundle()", "problems, B = get_bundle(")),
    ("one cube cell changed by 5 orders (data, re-signed)", data("dashboard_cube.csv", bump_cube)),
    ("one repeat-customer count changed (data, re-signed)", data("dashboard_repeat.csv", bump_repeat)),
    ("a validated Stage 4 CSV value changed by 0.1% (data, re-signed)", data("experiment_scenarios.csv", bump_stage4)),
    ("the cube dropped a whole city (data, re-signed)", data("dashboard_cube.csv", lambda df: df[df.city != "Mumbai"])),
]

def run_validator(app_dir):
    env = dict(os.environ, ZIPPTO_DASHBOARD_APP_DIR=str(app_dir), ZIPPTO_NO_LOG="1")
    env.pop("ZIPPTO_DASHBOARD_DATA", None)
    return subprocess.run([sys.executable, str(ROOT / "src" / "validate_dashboard.py")], env=env, capture_output=True, text=True, cwd=str(ROOT))

a, b = 0, len(MUTATIONS)
if len(sys.argv) > 1: a, b = [int(x) for x in sys.argv[1].split(":")]
if a == 0:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(SRC, Path(tmp) / "dashboard", ignore=shutil.ignore_patterns("__pycache__"))
        r = run_validator(Path(tmp) / "dashboard")
        print(("OK       " if r.returncode == 0 else "BROKEN   ") + "unmodified copy passes the full validation")
        assert r.returncode == 0, (r.stdout + r.stderr)[-1500:]
missed = []
for name, mutate in MUTATIONS[a:b]:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "dashboard"; shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("__pycache__")); mutate(d)
        r = run_validator(d); caught = r.returncode != 0
        msg = next((l for l in (r.stdout + r.stderr).splitlines() if l.startswith("FAIL") or "Error" in l), "")[:105]
        print(("CAUGHT   " if caught else "MISSED   ") + f"{name:68s} -> {msg}", flush=True)
        if not caught: missed.append(name)
assert not missed, f"validator missed: {missed}"
print(f"\nSlice {a}:{b}: all {len(MUTATIONS[a:b])} deliberate corruptions were caught.")
