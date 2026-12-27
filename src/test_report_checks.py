"""
test_report_checks.py -- proves the report validation (src/validate_report.py) can FAIL.
Copies the memo, report, PDFs and claims registry to a temp folder, corrupts ONE thing, runs the validator against that copy
(ZIPPTO_REPORT_ROOT) and requires a non-zero exit code. The unbroken copy must pass.   RUN: python src/test_report_checks.py
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); import md_to_pdf

FILES = ["docs/15_cfo_executive_memo.md", "docs/16_cfo_analytical_report.md", "reports/CFO_Executive_Memo.pdf", "reports/CFO_Analytical_Report.pdf", "outputs/report_claims.json"]
def sub(rel, old, new, count=1, after=None):
    def run(d):
        p = d / rel; t = p.read_text()
        if after: head, tail = t.split(after, 1); assert old in tail, f"target not found: {old[:40]}"; t = head + after + tail.replace(old, new, count)
        else: assert old in t, f"target not found in {rel}: {old[:40]}"; t = t.replace(old, new, count)
        p.write_text(t)
    return run
def claims(fn):
    def run(d):
        p = d / "outputs/report_claims.json"; j = json.loads(p.read_text()); fn(j); p.write_text(json.dumps(j))
    return run
def stale_pdf(md_rel, pdf_rel, old, new, compact):
    def run(d):
        t = (d / md_rel).read_text(); assert old in t; md_to_pdf.render(t.replace(old, new, 1), d / pdf_rel, "stale", compact=compact)
    return run
def pdf_swap(d): shutil.copyfile(d / "reports/CFO_Analytical_Report.pdf", d / "reports/CFO_Executive_Memo.pdf")
def bump(j): [c.update(value=c["value"] + 1000) for c in j["claims"] if c["key"] == "night_total_margin"]
def drop(j): j["claims"] = [c for c in j["claims"] if c["key"] != "fee_control"]

MUT = [
    ("a number in the memo markdown is altered (₹2,63,248 -> ₹2,36,248)", sub("docs/15_cfo_executive_memo.md", "2,63,248", "2,36,248")),
    ("a number in Part B of the report is altered (+14.85% -> +15.85%)", sub("docs/16_cfo_analytical_report.md", "+14.85%", "+15.85%", after="# Part B")),
    ("a registered value is wrong in the claims registry (night total +₹1,000)", claims(bump)),
    ("a stray unregistered number appears in the memo (₹12,345)", sub("docs/15_cfo_executive_memo.md", "Assignment was random", "Assignment (₹12,345) was random")),
    ("the memo recommends expansion ('do not expand it' removed)", sub("docs/15_cfo_executive_memo.md", "and do not expand it", "and expand it")),
    ("overclaiming wording added to the report ('This proves')", sub("docs/16_cfo_analytical_report.md", "## 1. Business problem and objectives\n", "## 1. Business problem and objectives\nThis proves the effect.\n")),
    ("a required report section is removed (statistical integrity)", sub("docs/16_cfo_analytical_report.md", "## 9. Statistical integrity: what the experiment does and does not support", "## 9. Notes")),
    ("the memo PDF is replaced by a multi-page document", pdf_swap),
    ("a city action is changed in the memo (Restrict -> Expand night service)", sub("docs/15_cfo_executive_memo.md", "| Restrict or pause pending a pilot |", "| Expand night service |")),
    ("the memo PDF is stale (rendered from a different number)", stale_pdf("docs/15_cfo_executive_memo.md", "reports/CFO_Executive_Memo.pdf", "₹3,93,850", "₹3,39,850", True)),
    ("the report PDF is stale (rendered from a different number)", stale_pdf("docs/16_cfo_analytical_report.md", "reports/CFO_Analytical_Report.pdf", "−₹6,31,513", "−₹6,13,513", False)),
    ("a registered figure is missing from the claims registry", claims(drop)),
    ("the break-even section loses one of its four measures", sub("docs/16_cfo_analytical_report.md", "Largest per-order waiver the observed lift could repay", "Waiver")),
    ("a projection is relabelled as observed in the memo", sub("docs/15_cfo_executive_memo.md", "[Projection: if every customer paid", "[Observed: if every customer paid")),
]
def run(d):
    env = dict(os.environ, ZIPPTO_REPORT_ROOT=str(d))
    return subprocess.run([sys.executable, str(ROOT / "src" / "validate_report.py")], env=env, capture_output=True, text=True, cwd=str(ROOT))
def fresh():
    d = Path(tempfile.mkdtemp())
    for f in FILES: (d / f).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / f, d / f)
    return d
d = fresh(); r = run(d); print(("OK       " if r.returncode == 0 else "BROKEN   ") + "unmodified copy passes all checks"); assert r.returncode == 0, (r.stdout + r.stderr)[-800:]; shutil.rmtree(d)
missed = []
for name, mutate in MUT:
    d = fresh(); mutate(d); r = run(d); caught = r.returncode != 0
    msg = next((l for l in (r.stdout + r.stderr).splitlines() if l.startswith("FAIL")), "")[:100]
    print(("CAUGHT   " if caught else "MISSED   ") + f"{name:72s} -> {msg}", flush=True)
    if not caught: missed.append(name)
    shutil.rmtree(d, ignore_errors=True)
assert not missed, f"validator missed: {missed}"
print(f"\nAll {len(MUT)} deliberate corruptions were caught.")
