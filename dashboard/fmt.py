"""Formatting helpers: Indian rupee grouping (12,34,567), compact lakh/crore, percentages."""
import math
import re

MINUS = "\u2212"        # typographic minus sign


def missing(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def _indian_group(whole: str) -> str:
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
    return f"{head},{tail}"


def inr(x, decimals=0, sign=False):
    """25000000 -> ₹2,50,00,000 ; -21.516 (2 dp) -> −₹21.52 ; None -> –"""
    if missing(x):
        return "\u2013"
    neg = x < 0
    s = f"{abs(round(float(x), decimals)):.{decimals}f}"
    whole, _, frac = s.partition(".")
    out = "\u20b9" + _indian_group(whole) + (f".{frac}" if frac else "")
    if neg and float(s) != 0:
        return MINUS + out
    return ("+" if sign and float(s) != 0 else "") + out


def inr_compact(x):
    """₹6.32 lakh / ₹1.88 crore for big numbers, exact rupees otherwise."""
    if missing(x):
        return "\u2013"
    a, neg = abs(float(x)), x < 0
    if a >= 1e7:
        t = f"\u20b9{a / 1e7:.2f} crore"
    elif a >= 1e5:
        t = f"\u20b9{a / 1e5:.2f} lakh"
    else:
        return inr(x, 0)
    return (MINUS if neg else "") + t


def pct(x, decimals=2, sign=False):
    if missing(x):
        return "\u2013"
    s = f"{abs(x):.{decimals}f}%"
    return (MINUS if x < 0 else ("+" if sign else "")) + s


def num(x, decimals=0):
    if missing(x):
        return "\u2013"
    s = f"{abs(x):,.{decimals}f}"
    return (MINUS if x < 0 else "") + s


def parse_number(text):
    """Inverse of the formatters for tests: '−₹6,31,513' -> -631513.0 ; '14.85%' -> 14.85 ; '₹6.32 lakh' -> 632000 (approx)."""
    t = str(text).replace(MINUS, "-").replace("\u20b9", "").replace(",", "").replace("%", "").replace("+", "").strip()
    mult = 1.0
    if t.endswith("lakh"): mult, t = 1e5, t[:-4]
    if t.endswith("crore"): mult, t = 1e7, t[:-5]
    return float(t.strip()) * mult
