"""
Process calculations: electricity from the equipment list and water from the electrolyser and cooling tower;
raw materials are always entered by the user (never calculated).

Basis: 1 tonne of main product. Hourly flows are at design capacity:
    product rate (kg/h) = capacity (t/y) * 1000 / operating hours (h/y)
"""
from __future__ import annotations

import copy
import math

import pandas as pd

R = 8.314  # kJ/(kmol K)

SOURCES = ["Purchased", "Made on site (no cost)", "Water (m³)"]
LOAD_KINDS = ["Specific energy (kWh per kg of flow)", "Fixed load (kW)"]


# ---------------------------------------------------------------------------
# Ready-made reactions (stoichiometry is exact; yields, pressures and kWh/kg are typical
# starting values that the user should check and change)
# ---------------------------------------------------------------------------
def _rx(name, nu, mw, source, price=0.0, excess=0.0, imported=False):
    return {"name": name, "nu": nu, "mw": mw, "excess_pct": excess, "source": source,
            "price_omr_t": price, "imported": imported}


def _comp(name, flow_from, p_in, p_out, t_in=40.0, mw=None, k=1.4, stages=1, eff=75.0, flow=0.0):
    return {"name": name, "flow_from": flow_from, "flow_kg_h": flow, "p_in_bar": p_in, "p_out_bar": p_out,
            "t_in_c": t_in, "gas_mw": mw, "k": k, "stages": stages, "eff_pct": eff}


def _pump(name, flow_from, p_in, p_out, rho=1000.0, eff=70.0, flow=0.0):
    return {"name": name, "flow_from": flow_from, "flow_kg_h": flow, "p_in_bar": p_in, "p_out_bar": p_out,
            "rho": rho, "eff_pct": eff}


def _load(name, kind, flow_from, value, flow=0.0, water=0.0, cool=100.0):
    return {"name": name, "kind": kind, "flow_from": flow_from, "flow_kg_h": flow, "value": value,
            "water_kg_per_kg": water, "cool_pct": cool}


PRESETS = {
    "Green ammonia: N₂ + 3H₂ → 2NH₃ (H₂ from electrolysis)": dict(
        equation="N2 + 3 H2 -> 2 NH3", prod_mw=17.031, prod_nu=2, yield_pct=98.0, dh_kj_mol=-45.9,
        reactants=[_rx("Hydrogen", 3, 2.016, SOURCES[1]), _rx("Nitrogen", 1, 28.014, SOURCES[1])],
        compressors=[_comp("Syngas compressor", "All feeds", 30, 200, mw=8.52, k=1.40, stages=2)],
        pumps=[],
        loads=[_load("Electrolyser", LOAD_KINDS[0], "Hydrogen", 52.0, water=8.94, cool=24.0),
               _load("Air separation unit (N₂)", LOAD_KINDS[0], "Nitrogen", 0.12)],
        bop_pct=5.0),
    "Water electrolysis: 2H₂O → 2H₂ + O₂": dict(
        equation="2 H2O -> 2 H2 + O2", prod_mw=2.016, prod_nu=2, yield_pct=99.0, dh_kj_mol=0.0,
        reactants=[],
        compressors=[_comp("H₂ compressor", "Product", 30, 80, mw=2.016, k=1.41, stages=1)],
        pumps=[], loads=[_load("Electrolyser", LOAD_KINDS[0], "Product", 52.0, water=8.94, cool=24.0)], bop_pct=5.0),
    "Methanol from CO₂: CO₂ + 3H₂ → CH₃OH + H₂O": dict(
        equation="CO2 + 3 H2 -> CH3OH + H2O", prod_mw=32.042, prod_nu=1, yield_pct=95.0, dh_kj_mol=-49.5,
        reactants=[_rx("Carbon dioxide", 1, 44.01, SOURCES[0]), _rx("Hydrogen", 3, 2.016, SOURCES[1])],
        compressors=[_comp("Feed compressor", "All feeds", 20, 80, mw=12.51, k=1.35, stages=2)],
        pumps=[], loads=[_load("Electrolyser", LOAD_KINDS[0], "Hydrogen", 52.0, water=8.94, cool=24.0)], bop_pct=5.0),
    "Methanol from syngas: CO + 2H₂ → CH₃OH": dict(
        equation="CO + 2 H2 -> CH3OH", prod_mw=32.042, prod_nu=1, yield_pct=95.0, dh_kj_mol=-90.6,
        reactants=[_rx("Carbon monoxide", 1, 28.01, SOURCES[0]), _rx("Hydrogen", 2, 2.016, SOURCES[0])],
        compressors=[_comp("Syngas compressor", "All feeds", 25, 80, mw=10.68, k=1.40, stages=2)],
        pumps=[], loads=[], bop_pct=5.0),
    "Urea: 2NH₃ + CO₂ → CO(NH₂)₂ + H₂O": dict(
        equation="2 NH3 + CO2 -> CO(NH2)2 + H2O", prod_mw=60.056, prod_nu=1, yield_pct=98.0, dh_kj_mol=0.0,
        reactants=[_rx("Ammonia", 2, 17.031, SOURCES[0]), _rx("Carbon dioxide", 1, 44.01, SOURCES[0])],
        compressors=[_comp("CO₂ compressor", "Carbon dioxide", 1.5, 150, mw=44.01, k=1.29, stages=4)],
        pumps=[_pump("Ammonia pump", "Ammonia", 18, 150, rho=610)], loads=[], bop_pct=5.0),
    "Custom (my own equipment)": dict(
        equation="", prod_mw=100.0, prod_nu=1, yield_pct=95.0, dh_kj_mol=0.0,
        reactants=[], compressors=[], pumps=[], loads=[], bop_pct=5.0),
}


def preset(name):
    d = copy.deepcopy(PRESETS[name])
    d["preset"] = name
    d.setdefault("water_extra_m3_t", 0.0)
    d.setdefault("coc", 4.0)
    return d


# ---------------------------------------------------------------------------
# Mass balance
# ---------------------------------------------------------------------------
def _f(x, default=0.0):
    try:
        v = float(x)
        return default if math.isnan(v) else v
    except (TypeError, ValueError):
        return default


def mass_balance(calc, capacity_t_y, hours_y):
    """Feed per tonne of product:  m_i = (nu_i / nu_p) * (MW_i / MW_p) / yield * (1 + excess)."""
    mw_p, nu_p = _f(calc.get("prod_mw"), 1.0), _f(calc.get("prod_nu"), 1.0)
    y = max(_f(calc.get("yield_pct"), 100.0), 0.1) / 100.0
    prod_kg_h = capacity_t_y * 1000.0 / hours_y if hours_y else 0.0
    rows = []
    for r in calc.get("reactants", []):
        if not str(r.get("name") or "").strip():
            continue
        t_per_t = (_f(r.get("nu")) / nu_p) * (_f(r.get("mw")) / mw_p) / y * (1 + _f(r.get("excess_pct")) / 100.0)
        rows.append({"Material": r["name"], "Source": r.get("source") or SOURCES[0],
                     "t per t product": t_per_t, "kg/h at design": t_per_t * prod_kg_h,
                     "t/y at design": t_per_t * capacity_t_y, "Price (OMR/t)": _f(r.get("price_omr_t")),
                     "Imported": bool(r.get("imported")), "MW": _f(r.get("mw"))})
    return pd.DataFrame(rows, columns=["Material", "Source", "t per t product", "kg/h at design", "t/y at design",
                                       "Price (OMR/t)", "Imported", "MW"]), prod_kg_h


_UNIT_KG = {"t": 1000.0, "kg": 1.0, "m³": 1000.0, "m3": 1000.0}


def material_flows(raw_materials, capacity_t_y, hours_y):
    """Hourly flows of the raw materials the user entered (per tonne of product) at design capacity."""
    prod_kg_h = capacity_t_y * 1000.0 / hours_y if hours_y else 0.0
    rows = []
    for r in raw_materials or []:
        if not str(r.get("name") or "").strip():
            continue
        per_kg = _UNIT_KG.get(str(r.get("unit") or "t").strip().lower(), 1000.0)
        rows.append({"Material": r["name"], "Source": SOURCES[0], "t per t product": _f(r.get("qty_per_t")),
                     "kg/h at design": _f(r.get("qty_per_t")) * per_kg * prod_kg_h / 1000.0,
                     "t/y at design": 0.0, "Price (OMR/t)": 0.0, "Imported": False, "MW": 0.0})
    return pd.DataFrame(rows, columns=["Material", "Source", "t per t product", "kg/h at design", "t/y at design",
                                       "Price (OMR/t)", "Imported", "MW"]), prod_kg_h


def materials_from_preset(calc):
    """Stoichiometric feeds of a preset (used only to pre-fill an empty raw-materials table)."""
    mb, _ = mass_balance(calc, 1.0, 1.0)
    return [{"name": r["Material"], "qty_per_t": round(r["t per t product"], 4), "unit": "t",
             "price_omr_per_unit": r["Price (OMR/t)"], "imported": False} for _, r in mb.iterrows()
            if r["Source"] != SOURCES[2]]


def flow_lookup(mb, prod_kg_h):
    flows = {r["Material"]: r["kg/h at design"] for _, r in mb.iterrows()}
    mws = {r["Material"]: r["MW"] for _, r in mb.iterrows()}
    flows["Product"] = prod_kg_h
    flows["All feeds"] = float(mb["kg/h at design"].sum()) if len(mb) else 0.0
    return flows, mws


def flow_options(raw_materials):
    return ["Manual"] + [r["name"] for r in raw_materials or [] if str(r.get("name") or "").strip()] + \
        ["Product", "All feeds"]


# ---------------------------------------------------------------------------
# Electricity
# ---------------------------------------------------------------------------
def compressor_kw(m_kg_h, p_in, p_out, t_in_c, mw, k, stages, eff):
    """Multistage isentropic compression with intercooling to the inlet temperature:
    W = N * m * k/(k-1) * R*T1/MW * [(P2/P1)^((k-1)/(N k)) - 1] / eta"""
    if m_kg_h <= 0 or p_out <= p_in or p_in <= 0 or mw <= 0 or k <= 1 or eff <= 0:
        return 0.0
    n = max(int(stages), 1)
    T1 = t_in_c + 273.15
    w = n * (k / (k - 1)) * (R * T1 / mw) * ((p_out / p_in) ** ((k - 1) / (n * k)) - 1)   # kJ/kg
    return m_kg_h / 3600.0 * w / (eff / 100.0)


def pump_kw(m_kg_h, p_in, p_out, rho, eff):
    """W = m * dP / (rho * eta)"""
    if m_kg_h <= 0 or p_out <= p_in or rho <= 0 or eff <= 0:
        return 0.0
    return m_kg_h / 3600.0 * (p_out - p_in) * 1e5 / rho / (eff / 100.0) / 1000.0


def electricity(calc, mb, prod_kg_h, capacity_t_y, hours_y):
    flows, mws = flow_lookup(mb, prod_kg_h)

    def flow(row):
        src = row.get("flow_from") or "Manual"
        return _f(row.get("flow_kg_h")) if src == "Manual" else flows.get(src, 0.0)

    items = []
    extra = {"cool_kw": 0.0, "load_water_kg_h": 0.0}
    for c in calc.get("compressors", []):
        if not str(c.get("name") or "").strip():
            continue
        m = flow(c)
        mw = _f(c.get("gas_mw")) or mws.get(c.get("flow_from"), 0.0)
        kw = compressor_kw(m, _f(c.get("p_in_bar")), _f(c.get("p_out_bar")), _f(c.get("t_in_c"), 40.0),
                           mw, _f(c.get("k"), 1.4), _f(c.get("stages"), 1), _f(c.get("eff_pct"), 75.0))
        items.append({"Equipment": c["name"], "Type": "Compressor", "Flow (kg/h)": m, "Power (kW)": kw})
    for p in calc.get("pumps", []):
        if not str(p.get("name") or "").strip():
            continue
        m = flow(p)
        kw = pump_kw(m, _f(p.get("p_in_bar")), _f(p.get("p_out_bar")), _f(p.get("rho"), 1000.0),
                     _f(p.get("eff_pct"), 70.0))
        items.append({"Equipment": p["name"], "Type": "Pump", "Flow (kg/h)": m, "Power (kW)": kw})
    for l in calc.get("loads", []):
        if not str(l.get("name") or "").strip():
            continue
        if (l.get("kind") or LOAD_KINDS[0]) == LOAD_KINDS[1]:
            m, kw = 0.0, _f(l.get("value"))
        else:
            m = flow(l)
            kw = m * _f(l.get("value"))
        extra["cool_kw"] += kw * _f(l.get("cool_pct"), 100.0) / 100.0
        extra["load_water_kg_h"] += m * _f(l.get("water_kg_per_kg"))
        items.append({"Equipment": l["name"], "Type": "Other load", "Flow (kg/h)": m, "Power (kW)": kw})
    df = pd.DataFrame(items, columns=["Equipment", "Type", "Flow (kg/h)", "Power (kW)"])
    main = float(df["Power (kW)"].sum()) if len(df) else 0.0
    # heat of compression and pumping ends up in the intercoolers / aftercoolers
    extra["cool_kw"] += float(df.loc[df["Type"].isin(["Compressor", "Pump"]), "Power (kW)"].sum()) if len(df) else 0.0
    bop = main * _f(calc.get("bop_pct"), 0.0) / 100.0
    if bop > 0:
        df = pd.concat([df, pd.DataFrame([{"Equipment": f"Balance of plant ({_f(calc.get('bop_pct')):g} %)",
                                           "Type": "Lighting, controls, cooling fans", "Flow (kg/h)": 0.0,
                                           "Power (kW)": bop}])], ignore_index=True)
    total_kw = main + bop
    kwh_per_t = total_kw * hours_y / capacity_t_y if capacity_t_y else 0.0
    if len(df):
        df["kWh per t product"] = df["Power (kW)"] * hours_y / capacity_t_y if capacity_t_y else 0.0
    return df, total_kw, kwh_per_t, extra


LATENT = 2400.0  # kJ/kg, latent heat of water evaporated in a cooling tower (~35 °C)


def water_balance(calc, mb, prod_kg_h, extra):
    """Water per tonne of product:
       reaction water (reactants marked 'Water') + water used by loads (e.g. electrolyser feed)
       + cooling-tower make-up = E * CoC / (CoC - 1), with evaporation E = Q / latent heat,
       Q = reaction heat + compressor/pump power + share of other loads lost as heat."""
    prod_t_h = prod_kg_h / 1000.0
    q_rx = max(-_f(calc.get("dh_kj_mol")), 0.0) * 1000.0 * (prod_kg_h / _f(calc.get("prod_mw"), 1.0)) / 3600.0  # kW
    q = q_rx + extra["cool_kw"]
    coc = max(_f(calc.get("coc"), 4.0), 1.1)
    evap = q * 3600.0 / LATENT                       # kg/h
    makeup = evap * coc / (coc - 1)                  # kg/h (evaporation + blowdown)
    rows = [("Water used by electrolyser / other loads", extra["load_water_kg_h"] / 1000.0 / prod_t_h if prod_t_h else 0),
            (f"Cooling-tower make-up (duty {q/1000:,.2f} MW, CoC {coc:g})", makeup / 1000.0 / prod_t_h if prod_t_h else 0),
            ("Process water, washing, steam losses (your input)", _f(calc.get("water_extra_m3_t")))]
    df = pd.DataFrame(rows, columns=["Water use", "m³ per t product"])
    return df, float(df["m³ per t product"].sum()), q, q_rx


def apply_to_inputs(inp, calc):
    """Calculate electricity and water from the equipment and write them into the project inputs.
    Raw materials stay as the user entered them."""
    cap, hrs = float(inp.get("capacity_t_y") or 0), float(inp.get("operating_hours") or 8000)
    mb, prod_kg_h = material_flows(inp.get("raw_materials"), cap, hrs)
    el, total_kw, kwh_t, extra = electricity(calc, mb, prod_kg_h, cap, hrs)
    wb, water, q, q_rx = water_balance(calc, mb, prod_kg_h, extra)
    inp["water_m3_per_t"] = water
    inp["electricity_kwh_per_t"] = kwh_t
    return {"mb": mb, "el": el, "total_kw": total_kw, "kwh_t": kwh_t, "wb": wb, "water": water,
            "q_kw": q, "q_rx_kw": q_rx, "prod_kg_h": prod_kg_h}
