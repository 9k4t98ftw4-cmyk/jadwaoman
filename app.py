"""
Oman Plant Feasibility Wizard
A step-by-step techno-economic feasibility tool for industrial projects in Oman.
Run locally:   streamlit run app.py
"""
import io
import json
import os

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import ai_assistant as ai
import charts
import engine as E
import process_calc as P
import report
from help_text import HELP

BASE = os.path.dirname(os.path.abspath(__file__))


def find_file(name, subfolder):
    """Look in the subfolder first, then in the main folder (files uploaded flat to GitHub)."""
    p = os.path.join(BASE, subfolder, name)
    return p if os.path.exists(p) else os.path.join(BASE, name)


DATA = {n: find_file(n, "data") for n in ("national_parameters.csv", "locations.csv", "sources.csv")}
EXAMPLES = {
    "OQ ammonia plant, Salalah (real project)": find_file("ammonia_salalah_oq.json", "case_studies"),
    "Methanol plant, Salalah": find_file("methanol_salalah.json", "case_studies"),
    "Green ammonia plant, Duqm (FYP design)": find_file("green_ammonia_duqm.json", "case_studies"),
}
OLD_NAMES = {"Muscat area (Madayn industrial city)": "Rusayl Industrial City (Madayn)"}
STEPS = ["1 · Project", "2 · Location", "3 · Materials & utilities", "4 · Costs & money", "5 · Results"]
FUELS = ["Natural gas", "LPG", "Both natural gas and LPG", "No fuel (electricity only)"]

st.set_page_config(page_title="Oman Plant Feasibility Wizard", page_icon="🏭", layout="wide")
st.markdown("""
<style>
div[data-testid="stMetric"] {background:#f5f8fb;border:1px solid #dde6ee;border-radius:10px;padding:10px 14px;}
.zone-card {background:#f5f8fb;border-left:5px solid #1f6fb2;border-radius:8px;padding:12px 16px;margin:6px 0 12px 0;}
.verdict-good {background:#eaf6ee;border-left:6px solid #2e8b57;border-radius:8px;padding:14px 18px;font-size:1.05rem;}
.verdict-bad {background:#fdeeee;border-left:6px solid #c0392b;border-radius:8px;padding:14px 18px;font-size:1.05rem;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Project state
# ---------------------------------------------------------------------------
def blank_project():
    d = E.inputs_to_dict(E.ProjectInputs())
    d.update(_title="My new project", _notes="", product="", capacity_t_y=0.0, purchased_equipment_omr=0.0,
             product_price_omr_t=0.0, omani_staff=0, expat_staff=0, location="Duqm (SEZAD)",
             _calc_mode="calc", _calc=P.preset("Custom (my own equipment)"))
    return d


def clean(d):
    base = E.inputs_to_dict(E.ProjectInputs())
    base.update(d)
    base["location"] = OLD_NAMES.get(base.get("location"), base.get("location"))
    base.setdefault("_title", base.get("product") or "Project")
    base.setdefault("_calc_mode", "manual" if "_calc" not in d else "calc")
    return base


def set_project(d):
    st.session_state.inp = clean(d)
    st.session_state.ver = st.session_state.get("ver", 0) + 1
    st.session_state.step_radio = STEPS[0]
    st.session_state.pop("sens_cfg", None)


if "inp" not in st.session_state:
    with open(EXAMPLES["OQ ammonia plant, Salalah (real project)"]) as f:
        set_project(json.load(f))
if "db_loc" not in st.session_state:
    st.session_state.db_nat = pd.read_csv(DATA["national_parameters.csv"])
    st.session_state.db_loc = pd.read_csv(DATA["locations.csv"])
    st.session_state.db_src = pd.read_csv(DATA["sources.csv"])

inp = st.session_state.inp


def K(name):
    """Widget key that changes when a new project is loaded, so the widgets show the new values."""
    return f"{name}_{st.session_state.ver}"


def get_db():
    return E.OmanDatabase.from_frames(st.session_state.db_nat, st.session_state.db_loc, st.session_state.db_src)


def num(label, field, scale=1.0, fmt=None, help_key=None, minv=0.0, maxv=None, step=None, col=None):
    """Number input bound to inp[field]. scale converts stored value to the shown value (e.g. 100 for %)."""
    where = col or st
    v = inp.get(field) or 0.0
    kw = dict(min_value=float(minv), key=K(field), help=HELP.get(help_key or "", None))
    if K(field) not in st.session_state:          # value only on first draw (avoids Streamlit state warnings)
        kw["value"] = float(v) * scale
    if maxv is not None:
        kw["max_value"] = float(maxv)
    if step is not None:
        kw["step"] = float(step)
    if fmt:
        kw["format"] = fmt
    out = where.number_input(label, **kw)
    inp[field] = out / scale
    return out


def stable_df(name, make):
    """Data editors need the same starting table on every rerun, otherwise added rows are duplicated.
    The table is rebuilt from the inputs only when the editor is drawn fresh (e.g. after changing step)."""
    init_key = K(name) + "_init"
    if K(name) not in st.session_state or init_key not in st.session_state:
        st.session_state[init_key] = make()
    return st.session_state[init_key]


def inum(label, field, help_key=None, minv=0, col=None):
    where = col or st
    out = where.number_input(label, min_value=int(minv), value=int(inp.get(field) or 0), step=1, key=K(field),
                             help=HELP.get(help_key or "", None))
    inp[field] = int(out)
    return out


def opt_price(label, field, db_value, help_key, col=None, fmt="%.4f"):
    """Price that falls back to the Oman database when left at 0."""
    where = col or st
    v = inp.get(field)
    out = where.number_input(f"{label} [Oman database: {db_value:g}]", min_value=0.0, value=float(v or 0.0),
                             format=fmt, key=K(field), help=HELP.get(help_key))
    inp[field] = out if out > 0 else None


def money(x):
    if x is None or pd.isna(x):
        return "n/a"
    a = abs(x)
    s = f"{a/1e6:,.1f} M" if a >= 1e6 else f"{a/1e3:,.0f} k" if a >= 1e3 else f"{a:,.0f}"
    return ("-" if x < 0 else "") + "OMR " + s


def pct(x):
    return "n/a" if x is None or pd.isna(x) else f"{x*100:.1f} %"


def yrs(x):
    return "never" if x is None or pd.isna(x) else f"{x:.1f} years"


def checklist(d):
    has_flows = bool(d.get("raw_materials")) or any((d.get(f) or 0) > 0 for f in
                                                    ("electricity_kwh_per_t", "water_m3_per_t", "gas_mmbtu_per_t", "lpg_t_per_t"))
    return [
        ("Product name", bool(str(d.get("product") or "").strip()), 1),
        ("Plant capacity (t/y)", (d.get("capacity_t_y") or 0) > 0, 1),
        ("Selling price (OMR/t)", (d.get("product_price_omr_t") or 0) > 0, 1),
        ("Location chosen", bool(d.get("location")), 2),
        ("Raw materials or utilities", has_flows, 3),
        ("Equipment cost, PEC (OMR)", (d.get("purchased_equipment_omr") or 0) > 0, 4),
        ("Staff numbers", (d.get("omani_staff") or 0) + (d.get("expat_staff") or 0) > 0, 4),
        ("Discount rate", (d.get("discount_rate") or 0) > 0, 4),
    ]


# ---------------------------------------------------------------------------
# Cached calculations
# ---------------------------------------------------------------------------
def frames_csv():
    return (st.session_state.db_nat.to_csv(index=False), st.session_state.db_loc.to_csv(index=False),
            st.session_state.db_src.to_csv(index=False))


def _db(nat, loc, src):
    return E.OmanDatabase.from_frames(pd.read_csv(io.StringIO(nat)), pd.read_csv(io.StringIO(loc)),
                                      pd.read_csv(io.StringIO(src)))


@st.cache_data(show_spinner=False)
def calc_main(inp_json, nat, loc, src):
    db = _db(nat, loc, src)
    p = E.inputs_from_dict(json.loads(inp_json))
    return E.run_model(p, db), E.minimum_selling_price(p, db), E.scenarios(p, db)


@st.cache_data(show_spinner=False)
def calc_locations(inp_json, nat, loc, src, with_msp):
    db = _db(nat, loc, src)
    return E.compare_locations(E.inputs_from_dict(json.loads(inp_json)), db, with_msp=with_msp)


@st.cache_data(show_spinner=False)
def calc_sensitivity(inp_json, nat, loc, src, metric, labels, rng):
    db = _db(nat, loc, src)
    p = E.inputs_from_dict(json.loads(inp_json))
    params = {l: E.SENSITIVITY_PARAMS[l] for l in labels}
    sens = E.sensitivity(p, db, delta=rng / 100, metric=metric, params=params)
    steps = sorted({-rng / 100, -rng / 200, 0.0, rng / 200, rng / 100})
    sp = E.spider(p, db, steps=steps, params=params, metric=metric)
    return sens, sp


def inp_json():
    return json.dumps(inp, default=str, sort_keys=True)


# ---------------------------------------------------------------------------
# Sidebar: start / save / navigate
# ---------------------------------------------------------------------------
sb = st.sidebar
sb.title("🏭 Oman Plant Feasibility")
sb.caption("Step-by-step feasibility study for any industrial project in Oman")

with sb.expander("📂 Start or open a project", expanded=False):
    choice = st.radio("Start from", ["New blank project"] + [f"Example: {k}" for k in EXAMPLES], key="start_choice")
    if st.button("Load", use_container_width=True, type="primary"):
        if choice == "New blank project":
            set_project(blank_project())
        else:
            with open(EXAMPLES[choice.replace("Example: ", "")]) as f:
                set_project(json.load(f))
        st.rerun()
    up = st.file_uploader("…or open a saved project (.json)", type="json", key="uploader")
    if up is not None and st.session_state.get("uploaded_name") != up.name + str(up.size):
        try:
            set_project(json.load(up))
            st.session_state.uploaded_name = up.name + str(up.size)
            st.rerun()
        except Exception as e:
            st.error(f"Could not read this file: {e}")

if "step_radio" not in st.session_state:
    st.session_state.step_radio = STEPS[0]
sb.markdown("### Steps")
step = sb.radio("Go to step", STEPS, key="step_radio", label_visibility="collapsed")
idx = STEPS.index(step)

checks = checklist(inp)
done = sum(ok for _, ok, _ in checks)
sb.markdown(f"### ✅ Inputs ready: {done}/{len(checks)}")
sb.progress(done / len(checks))
for name, ok, s in checks:
    sb.markdown(f"{'✅' if ok else '⬜'} {name} <span style='color:#888'>(step {s})</span>", unsafe_allow_html=True)

sb.download_button("💾 Save my project (.json)", json.dumps(inp, indent=2, default=str),
                   file_name=f"{(inp.get('_title') or 'project').replace(' ', '_')}.json", use_container_width=True)
sb.caption("Saved files can be opened again from **Start or open a project**.")


def raw_materials_editor():
        st.markdown("**🧪 Raw materials (per tonne of product)**")
        rm = stable_df("rm", lambda: pd.DataFrame(inp.get("raw_materials") or [],
                       columns=["name", "qty_per_t", "unit", "price_omr_per_unit", "imported"]))
        rm = st.data_editor(rm, num_rows="dynamic", use_container_width=True, key=K("rm"), column_config={
            "name": st.column_config.TextColumn("Material"),
            "qty_per_t": st.column_config.NumberColumn("Qty per t product", min_value=0.0, format="%.4f"),
            "unit": st.column_config.TextColumn("Unit (t, m³, kg…)"),
            "price_omr_per_unit": st.column_config.NumberColumn("Price (OMR/unit)", min_value=0.0, format="%.3f"),
            "imported": st.column_config.CheckboxColumn("Imported?")})
        inp["raw_materials"] = [
            {"name": str(r["name"] or ""), "qty_per_t": float(r["qty_per_t"] or 0), "unit": str(r["unit"] or "t"),
             "price_omr_per_unit": float(r["price_omr_per_unit"] or 0), "imported": bool(r["imported"])}
            for _, r in rm.fillna({"qty_per_t": 0, "price_omr_per_unit": 0, "imported": False}).iterrows()
            if str(r["name"] or "").strip() or (r["qty_per_t"] or 0) > 0]


def go(i):
    st.session_state.step_radio = STEPS[i]


def nav_buttons():
    st.divider()
    a, _, b = st.columns([1, 3, 1])
    if idx > 0:
        a.button(f"⬅️ Back", on_click=go, args=(idx - 1,), use_container_width=True, key=f"back{idx}")
    if idx < len(STEPS) - 1:
        b.button(f"Next: {STEPS[idx + 1].split('· ')[1]} ➡️", on_click=go, args=(idx + 1,),
                 use_container_width=True, type="primary", key=f"next{idx}")


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title(inp.get("_title") or "Project")
st.progress((idx + 1) / len(STEPS), text=f"Step {idx + 1} of {len(STEPS)}: {step.split('· ')[1]}")

db = get_db()
L = st.session_state.db_loc

# ---------------------------------------------------------------------------
# Step 1: Project
# ---------------------------------------------------------------------------
if idx == 0:
    st.subheader("What will the plant make, and how much?")
    st.caption("Fields marked ★ are needed for a result. Hover over (?) for help and typical values.")
    c1, c2 = st.columns([3, 2])
    with c1:
        inp["_title"] = st.text_input("Project title", value=inp.get("_title") or "", key=K("_title"))
        inp["product"] = st.text_input("★ Main product", value=inp.get("product") or "", key=K("product"),
                                       placeholder="e.g. Ammonia, Methanol, Urea, Polypropylene", help=HELP["prod"])
        a, b = st.columns(2)
        cap = num("★ Design capacity (t/y)", "capacity_t_y", fmt="%.0f", help_key="cap", step=1000, col=a)
        b.metric("Same capacity per day", f"{cap/365:,.0f} t/d")
        a, b = st.columns(2)
        price = num("★ Selling price (OMR/t)", "product_price_omr_t", fmt="%.2f", help_key="price", col=a)
        b.metric("Price in USD", f"{price * db.nat('usd_per_omr'):,.0f} USD/t")
        a, b, c = st.columns(3)
        num("Utilization (%)", "utilization", scale=100, maxv=100, help_key="util", col=a)
        num("First-year utilization (%)", "first_year_utilization", scale=100, maxv=100, help_key="util1", col=b)
        num("Operating hours (h/y)", "operating_hours", fmt="%.0f", maxv=8760, help_key="hrs", col=c)
        a, b, c = st.columns(3)
        inum("Plant life (years)", "lifetime_years", "life", minv=1, col=a)
        ncon = inum("Construction (years)", "construction_years", "ncon", minv=1, col=b)
        prof = inp.get("construction_profile") or []
        if len(prof) != ncon:
            prof = [round(1 / ncon, 4)] * ncon
        txt = c.text_input("CAPEX spent each year", value=", ".join(f"{x:g}" for x in prof),
                           key=K(f"prof{ncon}"), help=HELP["prof"])
        try:
            vals = [float(x) for x in txt.split(",") if x.strip()]
            if len(vals) != ncon or abs(sum(vals) - 1) > 0.01:
                raise ValueError
            inp["construction_profile"] = vals
        except ValueError:
            st.warning(f"Enter {ncon} numbers that add up to 1 (e.g. {', '.join(['%.2g' % (1/ncon)]*ncon)}). "
                       "An equal split is used for now.")
            inp["construction_profile"] = [1 / ncon] * ncon
        num("Price change per year (%)", "price_escalation", scale=100, minv=-20, help_key="pesc")
    with c2:
        st.info("**How to use this site**\n\n"
                "1. **Project**: what you make and the price.\n"
                "2. **Location**: pick one of 19 zones in Oman.\n"
                "3. **Materials & utilities**: feeds, electricity, water, gas or LPG.\n"
                "4. **Costs & money**: equipment cost, staff, loan.\n"
                "5. **Results**: NPV, IRR, cost per tonne, best location, sensitivity.\n\n"
                "Your own project: sidebar → **Start or open a project** → *New blank project*. "
                "Save it any time with **Save my project**.")
        if inp.get("_notes"):
            st.caption(f"📝 {inp['_notes']}")

# ---------------------------------------------------------------------------
# Step 2: Location
# ---------------------------------------------------------------------------
elif idx == 1:
    st.subheader("Where will the plant be built?")
    st.caption("Every special economic zone, free zone and Madayn industrial city in Oman. "
               "The zone changes the tax holiday, customs, VAT and land rent.")
    groups = list(dict.fromkeys(L["group"]))
    pick = st.multiselect("Show zone types", groups, default=groups, key="zone_filter")
    view = L[L["group"].isin(pick)] if pick else L

    c1, c2 = st.columns([3, 2])
    with c1:
        table = view[["location", "group", "governorate", "tax_holiday_years", "customs_on_imported_capex_pct",
                      "vat_applies", "land_rent_omr_m2_y", "sector_focus"]].rename(columns={
            "location": "Zone", "group": "Type", "governorate": "Governorate", "tax_holiday_years": "Tax holiday (y)",
            "customs_on_imported_capex_pct": "Customs on equipment (%)", "vat_applies": "VAT 5 %",
            "land_rent_omr_m2_y": "Land rent (OMR/m²/y)", "sector_focus": "Focus"})
        table["VAT 5 %"] = table["VAT 5 %"].map({0: "No", 1: "Yes"})
        st.dataframe(table, hide_index=True, use_container_width=True, height=420)
    with c2:
        m = view.dropna(subset=["lat", "lon"]).copy()
        m["color"] = m["location"].apply(lambda x: "#e0a458" if x == inp["location"] else "#1f6fb2")
        m["size"] = m["location"].apply(lambda x: 14000 if x == inp["location"] else 7000)
        st.map(m, latitude="lat", longitude="lon", color="color", size="size", zoom=5)
        st.caption("Orange = your chosen zone. Positions are approximate.")

    names = list(L["location"])
    cur = inp["location"] if inp["location"] in names else names[0]
    a, b = st.columns([2, 1])
    inp["location"] = a.selectbox("★ Choose the plant location", names, index=names.index(cur), key=K("location"))
    num("Land area (m²)", "land_area_m2", fmt="%.0f", help_key="land", col=b)

    z = L[L["location"] == inp["location"]].iloc[0]
    st.markdown(f"""<div class="zone-card"><b>{z['location']}</b> · {z['group']} · {z['governorate']}<br>
    🏷️ Tax holiday: <b>{int(z['tax_holiday_years'])} years</b> — {z['tax_holiday_note']} [{z['tax_holiday_source']}]<br>
    📦 Customs on imported equipment: <b>{z['customs_on_imported_capex_pct']:g} %</b> · VAT: <b>{'5 %' if z['vat_applies'] else 'none'}</b>
    · Land rent: <b>OMR {z['land_rent_omr_m2_y']:g}/m²/y</b> [{z['land_source']}]<br>
    🎯 Focus: {z['sector_focus']}<br><span style="color:#666">ℹ️ {z['notes']}</span></div>""", unsafe_allow_html=True)

    own = st.checkbox("Use my own tax-holiday period instead of the zone value",
                      value=inp.get("tax_holiday_override") is not None, key=K("hol_own"))
    if own:
        inp["tax_holiday_override"] = st.number_input("Tax holiday (years)", 0, 60,
                                                      int(inp.get("tax_holiday_override") or z["tax_holiday_years"]),
                                                      key=K("hol_val"))
    else:
        inp["tax_holiday_override"] = None

    with st.expander("✏️ Edit zone data (e.g. enter a real land-rent quote)"):
        st.caption("Change any number and the whole site uses it. Values marked 'user assumption' in the "
                   "source columns are placeholders.")
        cols = ["location", "tax_holiday_years", "customs_on_imported_capex_pct", "customs_on_imported_inputs_pct",
                "vat_applies", "land_rent_omr_m2_y", "land_source", "construction_cost_factor"]
        ed = st.data_editor(L[cols], hide_index=True, use_container_width=True, disabled=["location", "land_source"],
                            key="zone_editor")
        if st.button("Save zone changes"):
            for c in cols[1:]:
                st.session_state.db_loc[c] = ed[c].values
            st.success("Saved.")
            st.rerun()

    if checklist(inp)[1][1] and checklist(inp)[2][1] and checklist(inp)[5][1]:
        st.markdown("#### 🏆 Which zone is best for *this* project?")
        loc_df = calc_locations(inp_json(), *frames_csv(), False)
        chart = loc_df.set_index("Location")[["NPV (OMR)"]] / 1e6
        st.caption("NPV in million OMR for your current inputs")
        st.bar_chart(chart, horizontal=True, height=520)
        best = loc_df.iloc[0]
        st.success(f"Highest NPV: **{best['Location']}** ({money(best['NPV (OMR)'])}). "
                   f"Your choice: **{inp['location']}** "
                   f"({money(loc_df.loc[loc_df['Location'] == inp['location'], 'NPV (OMR)'].iloc[0])}).")
    else:
        st.info("Fill in capacity, price (step 1) and equipment cost (step 4) to see which zone gives the best NPV.")

# ---------------------------------------------------------------------------
# Step 3: Materials & utilities (+ live block flow diagram)
# ---------------------------------------------------------------------------
elif idx == 2:
    st.subheader("What goes in, and what comes out?")
    mode = st.radio("How should electricity and water be found?",
                    ["🧮 Calculate them from the process (recommended)", "✍️ I already know them (enter directly)"],
                    index=0 if inp.get("_calc_mode", "calc") == "calc" else 1, key=K("mode"), horizontal=True)
    inp["_calc_mode"] = "calc" if mode.startswith("🧮") else "manual"
    cap_ok = (inp.get("capacity_t_y") or 0) > 0
    if inp["_calc_mode"] == "calc" and not cap_ok:
        st.warning("Enter the plant capacity in step 1 first: all flows are calculated from it.")

    if inp["_calc_mode"] == "calc":
        if "_calc" not in inp or not inp["_calc"]:
            inp["_calc"] = P.preset(list(P.PRESETS)[0])
        calc = inp["_calc"]
        cv = st.session_state.setdefault("calc_ver", 0)

        def load_preset():
            inp["_calc"] = P.preset(st.session_state["preset_pick"])
            st.session_state.calc_ver += 1

        st.markdown("### 1️⃣ Raw materials (you enter them)")
        st.caption(HELP["rm"] + " The site does not calculate them; their flows are only used below to find the "
                   "compressor and pump power. If a material in 'Flow of' is not in this table, type the flow by hand.")
        raw_materials_editor()

        st.markdown("### ⚙️ Typical process to start from (optional)")
        a_, b_ = st.columns([3, 1])
        names = list(P.PRESETS)
        a_.selectbox("Fill the equipment lists with a typical process", names,
                     index=names.index(calc.get("preset")) if calc.get("preset") in names else len(names) - 1,
                     key="preset_pick", help="Loads typical compressors, pumps, electrolyser and heat of reaction. "
                                             "Your raw materials are not changed.")
        b_.write(""); b_.write("")
        b_.button("Load", on_click=load_preset, use_container_width=True)

        st.markdown("### 2️⃣ Electricity from the equipment")
        opts = P.flow_options(inp.get("raw_materials"))
        st.caption("Pick where each flow comes from (a reactant, the product or all feeds) so it is calculated, "
                   "or choose 'Manual' and type the flow.")
        t1, t2, t3 = st.tabs(["🌀 Compressors", "💧 Pumps", "🔌 Electrolysers & other loads"])
        with t1:
            cdf = stable_df(f"co{cv}", lambda: pd.DataFrame(calc["compressors"], columns=[
                "name", "flow_from", "flow_kg_h", "p_in_bar", "p_out_bar", "t_in_c", "gas_mw", "k", "stages", "eff_pct"]))
            cdf = st.data_editor(cdf, num_rows="dynamic", use_container_width=True, key=K(f"co{cv}"), column_config={
                "name": "Compressor", "flow_from": st.column_config.SelectboxColumn("Flow of", options=opts),
                "flow_kg_h": st.column_config.NumberColumn("Flow kg/h (if Manual)"),
                "p_in_bar": st.column_config.NumberColumn("P in (bar)"), "p_out_bar": st.column_config.NumberColumn("P out (bar)"),
                "t_in_c": st.column_config.NumberColumn("T in (°C)"),
                "gas_mw": st.column_config.NumberColumn("Gas MW", help="Empty = MW of the selected reactant"),
                "k": st.column_config.NumberColumn("k = Cp/Cv"), "stages": st.column_config.NumberColumn("Stages", step=1),
                "eff_pct": st.column_config.NumberColumn("Efficiency (%)")})
            calc["compressors"] = [r for r in cdf.to_dict("records") if str(r.get("name") or "").strip()]
            st.latex(r"W = N\,\dot m\,\frac{k}{k-1}\,\frac{R\,T_1}{MW}\left[\left(\frac{P_2}{P_1}\right)^{\frac{k-1}{N k}}-1\right]\Big/\eta")
        with t2:
            pdf_ = stable_df(f"pu{cv}", lambda: pd.DataFrame(calc["pumps"], columns=[
                "name", "flow_from", "flow_kg_h", "p_in_bar", "p_out_bar", "rho", "eff_pct"]))
            pdf_ = st.data_editor(pdf_, num_rows="dynamic", use_container_width=True, key=K(f"pu{cv}"), column_config={
                "name": "Pump", "flow_from": st.column_config.SelectboxColumn("Flow of", options=opts),
                "flow_kg_h": st.column_config.NumberColumn("Flow kg/h (if Manual)"),
                "p_in_bar": st.column_config.NumberColumn("P in (bar)"), "p_out_bar": st.column_config.NumberColumn("P out (bar)"),
                "rho": st.column_config.NumberColumn("Density (kg/m³)"), "eff_pct": st.column_config.NumberColumn("Efficiency (%)")})
            calc["pumps"] = [r for r in pdf_.to_dict("records") if str(r.get("name") or "").strip()]
            st.latex(r"W = \frac{\dot m\,\Delta P}{\rho\,\eta}")
        with t3:
            ldf = stable_df(f"lo{cv}", lambda: pd.DataFrame(calc["loads"], columns=[
                "name", "kind", "flow_from", "flow_kg_h", "value", "water_kg_per_kg", "cool_pct"]))
            ldf = st.data_editor(ldf, num_rows="dynamic", use_container_width=True, key=K(f"lo{cv}"), column_config={
                "name": "Equipment", "kind": st.column_config.SelectboxColumn("Type", options=P.LOAD_KINDS),
                "flow_from": st.column_config.SelectboxColumn("Flow of", options=opts),
                "flow_kg_h": st.column_config.NumberColumn("Flow kg/h (if Manual)"),
                "value": st.column_config.NumberColumn("kWh per kg  or  kW",
                                                       help="Electrolyser: about 50–55 kWh per kg H₂"),
                "water_kg_per_kg": st.column_config.NumberColumn("Water (kg per kg of flow)",
                                                                 help="Electrolyser: 8.94 kg water per kg H₂ (stoichiometry)"),
                "cool_pct": st.column_config.NumberColumn("Lost as heat (%)",
                                                          help="Share of the power that goes to cooling water. "
                                                               "Electrolyser: about 24 % (52 kWh/kg vs 39.4 kWh/kg HHV)")})
            calc["loads"] = [r for r in ldf.to_dict("records") if str(r.get("name") or "").strip()]
        calc["bop_pct"] = st.number_input("Balance of plant (% added for lighting, controls, fans…)", 0.0, 50.0,
                                          float(calc.get("bop_pct", 10.0)), key=K(f"bop{cv}"))
        res_calc = P.apply_to_inputs(inp, calc)
        el = res_calc["el"]
        a_, b_ = st.columns([3, 1])
        a_.dataframe(el.style.format({"Flow (kg/h)": "{:,.0f}", "Power (kW)": "{:,.0f}", "kWh per t product": "{:,.1f}"}),
                     hide_index=True, use_container_width=True)
        b_.metric("Total power", f"{res_calc['total_kw']/1000:,.2f} MW")
        b_.metric("Electricity per tonne", f"{res_calc['kwh_t']:,.0f} kWh/t")

        st.markdown("### 3️⃣ Water")
        a_, b_ = st.columns(2)
        calc["prod_mw"] = st.number_input("Product molar mass MW (g/mol) – used for the heat of reaction", 0.1,
                                          value=float(calc.get("prod_mw", 100.0)), key=K(f"pmw{cv}"))
        calc["coc"] = a_.number_input("Cooling tower cycles of concentration", 1.5, 10.0, float(calc.get("coc", 4.0)),
                                      key=K(f"coc{cv}"), help="Typical 3–6. Make-up = evaporation × CoC/(CoC−1).")
        calc["dh_kj_mol"] = b_.number_input("Heat of reaction ΔH (kJ per mol of product, negative = releases heat)",
                                            value=float(calc.get("dh_kj_mol", 0.0)), key=K(f"dh{cv}"))
        calc["water_extra_m3_t"] = st.number_input("Other water use (washing, steam losses), m³/t", 0.0,
                                                   value=float(calc.get("water_extra_m3_t", 0.0)), key=K(f"wx{cv}"))
        res_calc = P.apply_to_inputs(inp, calc)
        a_, b_ = st.columns([3, 1])
        a_.dataframe(res_calc["wb"].style.format({"m³ per t product": "{:.3f}"}), hide_index=True,
                     use_container_width=True)
        b_.metric("Water per tonne", f"{res_calc['water']:,.2f} m³/t")
        b_.metric("Heat to cooling water", f"{res_calc['q_kw']/1000:,.1f} MW")
        st.latex(r"Q = (-\Delta H)\,\dot n_p + W_{comp} + W_{pump} + \sum f_{heat} W_{load};\quad "
                 r"E = \frac{Q}{2400\ \mathrm{kJ/kg}};\quad \text{make-up} = E\,\frac{CoC}{CoC-1}")
        st.info(f"✅ Calculated and used in the economics: "
                f"**{inp['electricity_kwh_per_t']:,.0f} kWh/t** electricity, **{inp['water_m3_per_t']:,.2f} m³/t** water.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            raw_materials_editor()
        with c2:
            st.markdown("**⚡ Electricity and water (per tonne of product)**")
            num("Electricity (kWh/t)", "electricity_kwh_per_t", fmt="%.1f", help_key="elec")
            num("Water (m³/t)", "water_m3_per_t", fmt="%.2f", help_key="water")

    st.markdown("### 💲 Prices, fuel and other costs")
    c1, c2 = st.columns(2)
    with c1:
        opt_price("Electricity price OMR/kWh", "electricity_price_omr_kwh", db.nat("electricity_tariff"), "elecp")
        opt_price("Water price OMR/m³", "water_price_omr_m3", db.nat("water_tariff"), "waterp", fmt="%.3f")
        a, b = st.columns(2)
        num("Other variable (OMR/t)", "other_variable_omr_per_t", fmt="%.2f", help_key="othv", col=a)
        num("Transport to customer (OMR/t)", "logistics_omr_per_t", fmt="%.2f", help_key="logi", col=b)
    with c2:
        g, l_ = (inp.get("gas_mmbtu_per_t") or 0) > 0, (inp.get("lpg_t_per_t") or 0) > 0
        default = 2 if (g and l_) else 1 if l_ else 0 if g else 3
        fuel = st.radio("🔥 Which fuel does the plant use?", FUELS, index=default, key=K("fuel"), horizontal=True)
        if fuel in (FUELS[0], FUELS[2]):
            a, b = st.columns(2)
            num("Natural gas (MMBtu/t)", "gas_mmbtu_per_t", fmt="%.2f", help_key="gas", col=a)
            opt_price("Gas price USD/MMBtu", "gas_price_usd_mmbtu", db.nat("natural_gas_price"), "gasp", col=b, fmt="%.2f")
        else:
            inp["gas_mmbtu_per_t"] = 0.0
        if fuel in (FUELS[1], FUELS[2]):
            a, b = st.columns(2)
            num("LPG (t LPG per t product)", "lpg_t_per_t", fmt="%.4f", help_key="lpg", col=a)
            opt_price("LPG price USD/t", "lpg_price_usd_t", db.nat("lpg_price"), "lpgp", col=b, fmt="%.1f")
            st.caption("1 t of LPG ≈ 46 GJ ≈ 43.6 MMBtu.")
        else:
            inp["lpg_t_per_t"] = 0.0

    st.markdown("**♻️ By-products sold**")
    bp = stable_df("bp", lambda: pd.DataFrame(inp.get("byproducts") or [],
                   columns=["name", "qty_per_t", "unit", "price_omr_per_unit"]))
    bp = st.data_editor(bp, num_rows="dynamic", use_container_width=True, key=K("bp"), column_config={
        "name": st.column_config.TextColumn("By-product"),
        "qty_per_t": st.column_config.NumberColumn("Qty per t product", min_value=0.0, format="%.4f"),
        "unit": st.column_config.TextColumn("Unit"),
        "price_omr_per_unit": st.column_config.NumberColumn("Price (OMR/unit)", min_value=0.0, format="%.3f")})
    inp["byproducts"] = [
        {"name": str(r["name"] or ""), "qty_per_t": float(r["qty_per_t"] or 0), "unit": str(r["unit"] or "t"),
         "price_omr_per_unit": float(r["price_omr_per_unit"] or 0)}
        for _, r in bp.fillna({"qty_per_t": 0, "price_omr_per_unit": 0}).iterrows()
        if str(r["name"] or "").strip() or (r["qty_per_t"] or 0) > 0]

    st.markdown("#### 🧭 Block flow diagram (updates as you type)")
    if cap_ok:
        st.pyplot(charts.bfd_chart(E.inputs_from_dict(inp)))
        plt.close("all")
    else:
        st.info("Enter the plant capacity in step 1 to draw the diagram.")

# ---------------------------------------------------------------------------
# Step 4: Costs & money
# ---------------------------------------------------------------------------
elif idx == 3:
    st.subheader("How much does it cost to build and run?")
    t1, t2, t3 = st.tabs(["🏗️ Build cost (CAPEX)", "👷 Running cost (staff & fixed)", "🏦 Loan & economics"])

    with t1:
        c1, c2 = st.columns([3, 2])
        with c1:
            num("★ Purchased equipment cost, PEC (OMR)", "purchased_equipment_omr", fmt="%.0f", help_key="pec",
                step=100000)
            a, b = st.columns(2)
            num("Imported equipment (%)", "imported_equipment_share", scale=100, maxv=100, help_key="imp", col=a)
            num("Bought in Oman (%)", "domestic_capex_share", scale=100, maxv=100, help_key="dom", col=b)
            a, b = st.columns(2)
            num("Contingency (%)", "contingency_pct", scale=100, maxv=100, help_key="cont", col=a)
            num("Working capital (months of OPEX)", "working_capital_months_opex", help_key="wcm", col=b)
            with st.expander("Advanced: installation factors (fractions of PEC)"):
                f = stable_df("cf", lambda: pd.DataFrame({"Item": list(inp["capex_factors"].keys()),
                                                          "Factor": list(inp["capex_factors"].values())}))
                f = st.data_editor(f, hide_index=True, disabled=["Item"], key=K("cf"), use_container_width=True)
                inp["capex_factors"] = {r["Item"]: float(r["Factor"] or 0) for _, r in f.iterrows()}
                st.caption("Default values: Peters, Timmerhaus & West. FCI ≈ PEC × (1 + sum of factors) × (1 + contingency).")
        with c2:
            st.markdown("**🧮 No equipment cost yet? Estimate it (six-tenths rule)**")
            st.caption("Scale a known plant: PEC = PEC_ref × (Q / Q_ref)^n × (index now / index then)")
            ref_q = st.number_input("Reference plant capacity (t/y)", 0.0, value=365000.0, key="ref_q")
            ref_c = st.number_input("Reference plant PEC (OMR)", 0.0, value=53_000_000.0, key="ref_c")
            n_exp = st.number_input("Exponent n", 0.3, 1.0, 0.6, 0.05, key="ref_n")
            idx_r = st.number_input("Cost index ratio (CEPCI now / then)", 0.1, 5.0, 1.0, 0.05, key="ref_i")
            capq = inp.get("capacity_t_y") or 0
            est = ref_c * (capq / ref_q) ** n_exp * idx_r if ref_q > 0 and capq > 0 else 0.0
            st.metric("Estimated PEC for your capacity", money(est))

            def use_est(v=est):
                inp["purchased_equipment_omr"] = v
                st.session_state[K("purchased_equipment_omr")] = float(v)
            st.button("Use this estimate", on_click=use_est, disabled=est <= 0)
            st.caption("Default reference: OQ Salalah ammonia plant (365,000 t/y).")

    with t2:
        a, b = st.columns(2)
        inum("★ Omani staff", "omani_staff", "om", col=a)
        num("Omani salary (OMR/month)", "omani_salary_omr_month", fmt="%.0f", help_key="oms", col=b)
        a, b = st.columns(2)
        inum("Expatriate staff", "expat_staff", "ex", col=a)
        num("Expatriate salary (OMR/month)", "expat_salary_omr_month", fmt="%.0f", help_key="exs", col=b)
        tot = (inp["omani_staff"] or 0) + (inp["expat_staff"] or 0)
        zone_om = float(L.loc[L["location"] == inp["location"], "omanisation_pct"].iloc[0])
        if tot:
            share = inp["omani_staff"] / tot * 100
            (st.success if share >= zone_om else st.warning)(
                f"Omanisation: {share:.0f} % (zone guide: {zone_om:.0f} %).")
        a, b, c = st.columns(3)
        num("Maintenance (% of FCI/y)", "maintenance_pct_fci", scale=100, help_key="maint", col=a)
        num("Insurance (% of FCI/y)", "insurance_pct_fci", scale=100, help_key="ins", col=b)
        num("Overhead (% of labour)", "overhead_pct_labour", scale=100, help_key="ovh", col=c)
        num("Other fixed costs (OMR/y)", "other_fixed_omr_y", fmt="%.0f", help_key="othf")

    with t3:
        a, b, c = st.columns(3)
        num("Loan share (%)", "debt_fraction", scale=100, maxv=100, help_key="debt", col=a)
        num("Interest rate (%)", "interest_rate", scale=100, help_key="rate", col=b)
        inum("Loan years", "loan_tenor_years", "tenor", minv=1, col=c)
        a, b, c = st.columns(3)
        num("★ Discount rate (%)", "discount_rate", scale=100, help_key="disc", col=a)
        inum("Depreciation years", "depreciation_years", "depy", minv=1, col=b)
        tr = c.number_input(f"Corporate tax (%) [Oman: {db.nat('corporate_tax_rate'):g}]", 0.0, 100.0,
                            float(inp.get("tax_rate_override") or db.nat("corporate_tax_rate")), key=K("tax"),
                            help=HELP["taxr"])
        inp["tax_rate_override"] = None if tr == db.nat("corporate_tax_rate") else tr

# ---------------------------------------------------------------------------
# Step 5: Results
# ---------------------------------------------------------------------------
else:
    missing = [n for n, ok, s in checks if not ok]
    if any(not ok for n, ok, s in checks[:3]) or not checks[5][1]:
        st.error("Some required inputs are missing: " + ", ".join(missing) + ". Go back and fill them in "
                 "(see the checklist in the sidebar).")
        nav_buttons()
        st.stop()
    if missing:
        st.warning("Results are shown, but these inputs are still empty: " + ", ".join(missing))

    res, msp, sc = calc_main(inp_json(), *frames_csv())
    p = res["inputs"]
    ok = res["NPV"] > 0
    irr_txt = pct(res["IRR"])
    if ok:
        st.markdown(f"""<div class="verdict-good">✅ <b>The project looks feasible.</b> It earns {money(res['NPV'])}
        more than the {pct(p.discount_rate)} return the investor asks for (IRR {irr_txt}).
        The product can be sold down to <b>OMR {msp:,.1f}/t</b> before the project stops paying off.</div>""",
                    unsafe_allow_html=True)
    else:
        msp_txt = f"OMR {msp:,.1f}/t" if msp else "a much higher price"
        st.markdown(f"""<div class="verdict-bad">❌ <b>The project does not pay off at these inputs.</b>
        NPV is {money(res['NPV'])} (IRR {irr_txt}). The price would need to be at least <b>{msp_txt}</b>
        (now OMR {p.product_price_omr_t:,.1f}/t). Try another location, a lower equipment cost or check the
        sensitivity tab.</div>""", unsafe_allow_html=True)
    st.write("")
    m = st.columns(6)
    m[0].metric("Total investment (TCI)", money(res["TCI"]))
    m[1].metric("NPV", money(res["NPV"]))
    m[2].metric("IRR", irr_txt, help="Compare with the discount rate")
    m[3].metric("Cost per tonne (LCOP)", f"OMR {msp:,.1f}" if msp else "n/a",
                help="Levelized cost of production = the price at which NPV = 0")
    m[4].metric("Payback", yrs(res["payback_simple"]))
    m[5].metric("Break-even", pct(res["breakeven_pct_capacity"]), help="Share of capacity needed to cover costs")

    tabs = st.tabs(["📈 Money over time", "🧭 Flow diagram", "🎛️ Sensitivity", "📍 All locations",
                    "🌦️ Scenarios", "💬 Explanation", "⬇️ Download"])

    with tabs[0]:
        cf = res["cashflow"]
        c1, c2 = st.columns(2)
        ycol = "Year" if "Year" in cf.columns else cf.columns[0]
        cum_col = [c for c in cf.columns if "umulative" in c]
        with c1:
            st.markdown("**Cumulative cash flow (million OMR)**")
            if cum_col:
                st.line_chart(cf.set_index(ycol)[cum_col] / 1e6)
            else:
                st.pyplot(charts.cashflow_chart(cf)); plt.close("all")
        with c2:
            st.markdown("**Yearly running cost (million OMR)**")
            o = {**res["opex_ss"]["variable"], **res["opex_ss"]["fixed"]}
            o = pd.Series({k: v / 1e6 for k, v in o.items() if v > 0}).sort_values()
            st.bar_chart(o, horizontal=True)
        a, b = st.columns(2)
        a.markdown("**Investment breakdown**")
        a.dataframe(pd.DataFrame({"Item": list(res["capex"].keys()),
                                  "OMR": [f"{v:,.0f}" for v in res["capex"].values()]}),
                    hide_index=True, use_container_width=True)
        b.markdown("**Year-by-year cash flow**")
        b.dataframe(cf, hide_index=True, use_container_width=True, height=380)

    with tabs[1]:
        st.pyplot(charts.bfd_chart(p)); plt.close("all")
        if inp.get("_calc_mode") == "calc" and inp.get("_calc"):
            rc = P.apply_to_inputs(dict(inp), inp["_calc"])
            st.markdown("**How electricity and water were calculated**")
            b_, c_ = st.columns(2)
            b_.caption(f"Electricity: {rc['kwh_t']:,.0f} kWh/t"); b_.dataframe(rc["el"][["Equipment", "Power (kW)"]],
                                                                             hide_index=True, use_container_width=True)
            c_.caption(f"Water: {rc['water']:,.2f} m³/t"); c_.dataframe(rc["wb"], hide_index=True,
                                                                         use_container_width=True)

    with tabs[2]:
        st.caption("Change one input at a time and see how the result moves. You choose what to test.")
        a, b, c = st.columns([1, 2, 1])
        metric = a.selectbox("Result to watch", list(E.SENSITIVITY_METRICS),
                             format_func=lambda x: E.SENSITIVITY_METRICS[x], key="s_metric")
        labels = b.multiselect("Inputs to change", list(E.SENSITIVITY_PARAMS), default=E.DEFAULT_SENSITIVITY,
                               key="s_params")
        rng = c.slider("Change by ± (%)", 5, 50, 20, 5, key="s_rng")
        if labels:
            sens, sp = calc_sensitivity(inp_json(), *frames_csv(), metric, tuple(labels), rng)
            x, y = st.columns(2)
            x.pyplot(charts.tornado_chart(sens, metric)); plt.close("all")
            y.pyplot(charts.spider_chart(sp, metric)); plt.close("all")
            top = sens.iloc[-1]["Parameter"]
            st.info(f"**{top}** has the biggest effect on {E.SENSITIVITY_METRICS[metric].lower()}. "
                    "'Plant capacity' also rescales the equipment cost with the six-tenths rule (sizing).")
            st.dataframe(sens.iloc[::-1], hide_index=True, use_container_width=True)
        else:
            st.warning("Pick at least one input.")

    with tabs[3]:
        loc_df = calc_locations(inp_json(), *frames_csv(), True)
        st.caption("The same project calculated in every one of the 19 zones of Oman.")
        st.bar_chart(loc_df.set_index("Location")[["NPV (OMR)"]] / 1e6, horizontal=True, height=560)
        st.caption("NPV in million OMR")
        show = loc_df.copy()
        for c_ in ["Land rent (OMR/y)", "FCI (OMR)", "TCI (OMR)", "NPV (OMR)"]:
            show[c_] = show[c_].map(lambda v: f"{v:,.0f}")
        show["IRR"] = show["IRR"].map(pct)
        show["MSP (OMR/t)"] = show["MSP (OMR/t)"].map(lambda v: f"{v:,.1f}" if v else "n/a")
        show = show.rename(columns={"MSP (OMR/t)": "LCOP (OMR/t)"})
        st.dataframe(show, hide_index=True, use_container_width=True)

    with tabs[4]:
        st.caption("Optimistic: price +10 %, equipment −10 %, feeds/energy −10 %. "
                   "Pessimistic: price −10 %, equipment +15 %, feeds/energy +10 %.")
        rows = [{"Scenario": k, "NPV": money(v["NPV"]), "IRR": pct(v["IRR"]),
                 "Payback": yrs(v["payback_simple"])} for k, v in sc.items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        st.bar_chart(pd.Series({k: v["NPV"] / 1e6 for k, v in sc.items()}, name="NPV (million OMR)"))

    loc_all = calc_locations(inp_json(), *frames_csv(), True)
    summary = ai.results_summary(res, loc_all, None, sc, msp)
    with tabs[5]:
        key = ""
        try:
            key = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:
            key = os.environ.get("GEMINI_API_KEY", "")
        if st.button("✨ Explain my results with AI (Gemini)" if key else "Explain my results"):
            with st.spinner("Writing..."):
                try:
                    st.session_state.expl = ai.interpret(summary, key, ai.DEFAULT_MODEL) if key \
                        else ai.rule_based_interpretation(summary)
                except Exception as e:
                    st.session_state.expl = ai.rule_based_interpretation(summary) + f"\n\n_(AI not reachable: {e})_"
        st.markdown(st.session_state.get("expl") or ai.rule_based_interpretation(summary))
        if not key:
            st.caption("Offline explanation (no AI key set). Add GEMINI_API_KEY in the app secrets for AI text.")

    with tabs[6]:
        a, b, c = st.columns(3)
        a.download_button("💾 Project inputs (.json)", json.dumps(inp, indent=2, default=str), "project.json",
                          use_container_width=True)
        b.download_button("📊 Cash flow table (.csv)", res["cashflow"].to_csv(index=False), "cash_flow.csv",
                          use_container_width=True)
        if c.button("📄 Build PDF report", use_container_width=True):
            with st.spinner("Building report..."):
                sens_r, _ = calc_sensitivity(inp_json(), *frames_csv(), "NPV", tuple(E.DEFAULT_SENSITIVITY), 20)
                st.session_state.pdf2 = report.build_report(res, msp, sens_r, sc, loc_all, db,
                                                            st.session_state.get("expl") or
                                                            ai.rule_based_interpretation(summary))
        if st.session_state.get("pdf2"):
            c.download_button("⬇️ Download PDF", st.session_state.pdf2, "feasibility_report.pdf",
                              use_container_width=True)
        with st.expander("📚 Data sources"):
            st.dataframe(st.session_state.db_src, hide_index=True, use_container_width=True)

nav_buttons()
