"""Page 1: Patients — patient search and visits by specialty."""
from datetime import date, timedelta

import streamlit as st

import db

st.title("Patients")

# ---------- filters (one row, shared by the table and the chart) ----------
today = date.today()
f1, f2, f3, f4 = st.columns([3, 2, 3, 1], vertical_alignment="bottom")
name = f1.text_input("Search by name")
plan = f2.selectbox("Insurance plan", ["All plans"] + db.insurance_plans())
picked = f3.date_input("Visit date range", value=(today - timedelta(days=180), today))
active_only = f4.checkbox("Active only", value=True)
plan = None if plan == "All plans" else plan

# ---------- table (left) and chart (right), side by side ----------
left, right = st.columns([3, 2], gap="large")

with left:
    # User-controlled query: name search + insurance filter + active toggle
    patients = db.search_patients(name=name, plan=plan, active_only=active_only)
    st.subheader(f"{len(patients)} patients")
    st.dataframe(patients, hide_index=True, width="stretch", height=420)

with right:
    st.subheader("Visits by specialty")
    if len(picked) == 2:                  # wait until both dates are chosen
        start, end = picked
        # Same filters as the table, so the chart follows the search
        visits = db.visits_by_specialty(start, end, name=name, plan=plan,
                                        active_only=active_only)
        st.bar_chart(visits, x="specialty", y="visits", horizontal=True,
                     sort="-visits", x_label="", y_label="Completed visits",
                     height=380)
        st.caption(f"{int(visits['visits'].sum())} completed visits, "
                   f"{start:%b %d, %Y} to {end:%b %d, %Y}")
    else:
        st.info("Pick an end date to see the chart.")
