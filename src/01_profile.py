"""
01_profile.py  --  Stage 1, Part B: profile every raw file.

Purpose : describe each file (rows, columns, types, missing, uniques, ranges,
          categorical values) WITHOUT changing anything.
Input   : raw/*.csv, raw/cost_sheet.json, raw/*.md
Output  : docs/01_dataset_profile.md
Run     : python scripts/01_profile.py        (from the project root)
Note    : all CSVs are read as strings first, so nothing is silently converted
          (e.g. blank -> NaN, or 'False' -> bool) before we have looked at it.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
OUT = ROOT / "docs" / "01_dataset_profile.md"

lines = []
def w(s=""):
    lines.append(s)

def numeric_summary(series):
    """Return min/max/mean for a string column, or None if not numeric."""
    n = pd.to_numeric(series.replace("", pd.NA), errors="coerce")
    bad = n.isna().sum() - series.replace("", pd.NA).isna().sum()
    if n.notna().sum() == 0:
        return None
    return dict(min=n.min(), max=n.max(), mean=round(n.mean(), 3), non_numeric=int(bad))

for csv in sorted(RAW.glob("*.csv")):
    df = pd.read_csv(csv, dtype=str, keep_default_na=False)
    w(f"## {csv.name}")
    w(f"- rows: **{len(df):,}**, columns: **{df.shape[1]}**")
    w("")
    w("| column | blank/missing | unique | numeric summary | top values |")
    w("|---|---:|---:|---|---|")
    for c in df.columns:
        blanks = int((df[c].str.strip() == "").sum())
        nuniq = df[c].nunique()
        num = numeric_summary(df[c])
        top = ""
        if nuniq <= 15:
            top = ", ".join(f"`{k}`:{v}" for k, v in df[c].value_counts().items())
        w(f"| {c} | {blanks:,} | {nuniq:,} | {num if num else ''} | {top} |")
    # leading/trailing whitespace check
    ws = {c: int((df[c] != df[c].str.strip()).sum()) for c in df.columns}
    ws = {k: v for k, v in ws.items() if v}
    w("")
    w(f"- values with leading/trailing whitespace: {ws if ws else 'none'}")
    idcol = df.columns[0]
    w(f"- first column `{idcol}`: unique {df[idcol].nunique():,} of {len(df):,} rows "
      f"(duplicated rows by this key: {int(df[idcol].duplicated().sum()):,})")
    for c in df.columns:
        if "date" in c or c.endswith("_at"):
            w(f"- `{c}` raw-string min / max: {df[c].min()} / {df[c].max()}")
    w("")

w("## cost_sheet.json")
w("```json")
w(json.dumps(json.loads((RAW / "cost_sheet.json").read_text()), indent=2))
w("```")
w("")
for md in ["README.md", "questions.md"]:
    txt = (RAW / md).read_text()
    w(f"## {md}  ({len(txt.splitlines())} lines, {len(txt)} chars) - read in full, see raw/{md}")
    w("")

w("## Keys, README/brief comparison, relationships")
w("")
w("| table | candidate primary key | foreign keys |")
w("|---|---|---|")
w("| orders | order_id is NOT unique in raw (duplicates); unique after dedup. Refund rows use `<orig>-R` | customer_id, store_id, rider_id |")
w("| customers | customer_id | - |")
w("| experiment_assignment | customer_id (1:1 with customers) | customer_id -> customers |")
w("| stores | store_id | - |")
w("| riders | rider_id | - |")
w("| cost_rider_by_hour | hour | - |")
w("")
w("| claim | source | actual | match? |")
w("|---|---|---|---|")
w("| ~340,000 raw order rows | README | 340,249 | yes |")
w("| ~300,000 orders | brief | 340,249 raw; far fewer after cleaning (see Output 2 waterfall) | consistent if brief means cleaned |")
w("| 16 weeks from 3 Aug 2026 | README | 2026-08-03 .. 2026-11-22 (IST) | yes |")
w("| 4 cities | brief | 4 canonical cities (13 raw spellings) | yes |")
w("| random half free delivery | brief | 21,098 / 20,902 | yes (SRM test in Output 2) |")
w("| data files unchanged from v1 | README | cannot verify (no v1 supplied) | n/a |")
w("")
w("```mermaid")
w("erDiagram")
w("  CUSTOMERS ||--|| EXPERIMENT_ASSIGNMENT : has")
w("  CUSTOMERS ||--o{ ORDERS : places")
w("  STORES ||--o{ ORDERS : fulfils")
w("  RIDERS ||--o{ ORDERS : delivers")
w("  ORDERS ||--o| REFUND_ROWS : 'order_id-R'")
w("```")
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}")
