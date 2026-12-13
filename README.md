# Oman Plant Feasibility Wizard

A step-by-step techno-economic feasibility tool for any industrial project in Oman (Streamlit).

**Steps:** 1 Project → 2 Location (19 zones: SEZAD Duqm, Al Dhahirah, Al Rawdah, Khazaen, Sohar / Salalah / Al Mazunah /
Muscat Airport free zones, 10 Madayn industrial cities, mainland) → 3 Materials & utilities (electricity and water calculated from the equipment and cooling duty; natural gas and/or LPG,
live block flow diagram) → 4 Costs & money (six-tenths PEC estimator) → 5 Results (NPV, IRR, LCOP, payback,
break-even, user-controlled sensitivity, all-location comparison, scenarios, PDF report).

Enter your own project: sidebar → *Start or open a project* → *New blank project*. Save/open projects as .json.

Run locally: `pip install -r requirements.txt` then `streamlit run app.py`.
Optional AI text: add `GEMINI_API_KEY` in the Streamlit secrets; without it an offline explanation is used.
Zone data and sources: `locations.csv`, `sources.csv` (S1–S32). Land rents marked "user assumption" are placeholders.
