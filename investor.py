"""
Investor decision: will the project succeed?

1. Monte Carlo risk analysis - the uncertain inputs are drawn from triangular distributions
   (low, most likely = base value, high) and the model is run many times.
   Chance of success = share of runs with NPV > 0.
2. Investor scorecard - the project is checked against the investor's hurdles.
3. "What must be true" - the limits at which the project stops paying off (NPV = 0).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import engine as E

# uncertain inputs: label -> (engine key, low change %, high change %)
DEFAULT_RISKS = [
    ("Product price", "product_price_omr_t", -20, 15),
    ("Purchased equipment cost", "purchased_equipment_omr", -10, 30),
    ("Raw material prices", "_raw_materials", -10, 20),
    ("Electricity price", "_electricity", -10, 20),
    ("Natural gas price", "_gas", -15, 25),
    ("LPG price", "_lpg", -15, 25),
    ("Capacity utilization", "utilization", -15, 5),
]

DEFAULT_HURDLES = {"min_irr_pct": None,        # None = discount rate
                   "max_payback_y": 10.0,
                   "max_breakeven_pct": 70.0,
                   "min_margin_pct": 10.0,
                   "min_chance_pct": 70.0}


def risks_table():
    return pd.DataFrame([{"Uncertain input": l, "Low (%)": lo, "High (%)": hi} for l, _, lo, hi in DEFAULT_RISKS])


def monte_carlo(p, db, risks: pd.DataFrame, n: int = 500, seed: int = 7) -> pd.DataFrame:
    keys = {l: k for l, k, _, _ in DEFAULT_RISKS}
    rng = np.random.default_rng(seed)
    rows = []
    active = [(keys[r["Uncertain input"]], float(r["Low (%)"]) / 100, float(r["High (%)"]) / 100)
              for _, r in risks.iterrows() if r["Uncertain input"] in keys and r["High (%)"] > r["Low (%)"]]
    for _ in range(int(n)):
        q = p.copy()
        for key, lo, hi in active:
            ch = rng.triangular(lo, 0.0, hi) if lo < 0 < hi else rng.uniform(lo, hi)
            E._apply_change(q, key, 1 + ch, db)
        r = E.run_model(q, db)
        rows.append({"NPV": r["NPV"], "IRR": r["IRR"], "Payback": r["payback_simple"]})
    return pd.DataFrame(rows)


def _solve(f, lo, hi, it=60):
    """Bisection for f(x) = 0 on [lo, hi]; None if no sign change."""
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        return None
    for _ in range(it):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return 0.5 * (lo + hi)


def limits(p, db):
    """Largest equipment cost and lowest utilization that still give NPV = 0."""
    def npv_pec(fac):
        q = p.copy(); q.purchased_equipment_omr *= fac
        return E.run_model(q, db)["NPV"]

    def npv_util(u):
        q = p.copy(); q.utilization = u; q.first_year_utilization = min(q.first_year_utilization, u)
        return E.run_model(q, db)["NPV"]

    f_pec = _solve(npv_pec, 0.01, 10.0)
    u_min = _solve(npv_util, 0.05, 1.0)
    return {"max_pec": f_pec * p.purchased_equipment_omr if f_pec else None, "pec_factor": f_pec,
            "min_util": u_min}


def decide(res, msp, mc: pd.DataFrame, hurdles: dict):
    p = res["inputs"]
    min_irr = hurdles.get("min_irr_pct")
    min_irr = p.discount_rate if min_irr is None else min_irr / 100
    chance = float((mc["NPV"] > 0).mean()) if len(mc) else float("nan")
    price = p.product_price_omr_t
    margin = (price - msp) / price if (msp and price) else float("nan")
    irr = res["IRR"]
    pb = res["payback_simple"]
    be = res["breakeven_pct_capacity"]
    checks = [
        ("Creates value (NPV > 0)", res["NPV"] > 0, f"NPV = OMR {res['NPV']/1e6:,.1f} M", True),
        (f"Return beats the investor's minimum (IRR ≥ {min_irr*100:.1f} %)",
         irr is not None and irr >= min_irr, f"IRR = {irr*100:.1f} %" if irr is not None else "IRR not defined", True),
        (f"Chance of success ≥ {hurdles['min_chance_pct']:.0f} %", chance * 100 >= hurdles["min_chance_pct"],
         f"{chance*100:.0f} % of {len(mc)} simulations make money", True),
        (f"Money back within {hurdles['max_payback_y']:.0f} years", pb is not None and pb <= hurdles["max_payback_y"],
         f"Payback = {pb:.1f} years" if pb is not None else "Never paid back", False),
        (f"Safety margin on price ≥ {hurdles['min_margin_pct']:.0f} %",
         not np.isnan(margin) and margin * 100 >= hurdles["min_margin_pct"],
         f"Price is {margin*100:.0f} % above the cost per tonne" if not np.isnan(margin) else "n/a", False),
        (f"Breaks even below {hurdles['max_breakeven_pct']:.0f} % of capacity",
         not np.isnan(be) and be * 100 <= hurdles["max_breakeven_pct"],
         f"Break-even at {be*100:.0f} % of capacity" if not np.isnan(be) else "n/a", False),
    ]
    critical_ok = all(ok for _, ok, _, crit in checks if crit)
    passed = sum(ok for _, ok, _, _ in checks)
    if critical_ok and passed == len(checks):
        verdict, level = "INVEST — the project is likely to succeed", "good"
    elif res["NPV"] > 0 and chance >= 0.5:
        verdict, level = "INVEST WITH CAUTION — profitable, but with real risks", "warn"
    else:
        verdict, level = "DO NOT INVEST — the project is likely to lose money", "bad"
    pct = mc["NPV"].quantile([0.1, 0.5, 0.9]).tolist() if len(mc) else [np.nan] * 3
    return {"verdict": verdict, "level": level, "chance": chance, "checks": checks, "passed": passed,
            "margin": margin, "p10": pct[0], "p50": pct[1], "p90": pct[2], "min_irr": min_irr}
