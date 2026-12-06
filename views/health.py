"""Page 3: Patient health: vitals and visit notes from MongoDB."""
import altair as alt
import streamlit as st

import db

st.title("Patient health")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

left, right = st.columns([3, 2], gap="large")

with left:
    # ---------- pick a patient ----------
    patients = db.patient_options()
    names = dict(zip(patients["patient_id"], patients["patient_name"]))
    p1, p2 = st.columns([3, 1], vertical_alignment="bottom")
    patient_id = p1.selectbox("Patient", list(names),
                              format_func=lambda pid: f"{names[pid]} (#{pid})")

    # ---------- add vitals (write to MongoDB) ----------
    with p2.popover("Add vitals", width="stretch"):
        with st.form("add_vitals", clear_on_submit=True):
            st.write(f"New reading for **{names[patient_id]}**")
            a, b = st.columns(2)
            systolic = a.number_input("Systolic", 70, 250, 120)
            diastolic = b.number_input("Diastolic", 40, 150, 80)
            heart_rate = a.number_input("Heart rate", 30, 220, 72)
            temp = b.number_input("Temp (°F)", 93.0, 108.0, 98.6, step=0.1)
            glucose = a.number_input("Glucose (optional)", 0, 600, 0,
                                     help="Leave at 0 if not measured")
            if st.form_submit_button("Save", type="primary"):
                db.add_vitals(patient_id, systolic, diastolic, heart_rate, temp, glucose)
                st.session_state.flash = (f"Saved {systolic}/{diastolic} for "
                                          f"{names[patient_id]}.")
                st.rerun()

    # ---------- blood pressure chart (access pattern 1) ----------
    vitals = db.patient_vitals(patient_id)
    st.subheader("Blood pressure")
    if vitals.empty:
        st.info("No vitals recorded for this patient yet.")
    else:
        bp = vitals.melt(id_vars="recorded_at", value_vars=["systolic", "diastolic"],
                         var_name="reading", value_name="mmHg")
        chart = alt.Chart(bp).mark_line(point=True).encode(
            x=alt.X("recorded_at:T", title=None),
            y=alt.Y("mmHg:Q", scale=alt.Scale(zero=False)),
            color=alt.Color("reading:N", title=None,
                            legend=alt.Legend(orient="top")),
            tooltip=["recorded_at:T", "reading", "mmHg"],
        ).properties(height=200)
        st.altair_chart(chart, width="stretch")
        latest = vitals.iloc[0]
        st.caption(f"{len(vitals)} readings. Latest: "
                   f"{latest.systolic}/{latest.diastolic} mmHg, "
                   f"{latest.heart_rate} bpm, {latest.temperature_f} °F, "
                   f"{latest.recorded_at:%b %d, %Y %I:%M %p}")

    # ---------- this patient's visit notes ----------
    st.subheader("Visit notes")
    notes = db.patient_notes(patient_id)
    if notes.empty:
        st.info("No visit notes for this patient.")
    else:
        providers = db.providers()
        prov_names = dict(zip(providers["provider_id"], providers["provider_name"]))
        notes["provider"] = notes["provider_id"].map(prov_names)
        st.dataframe(notes[["created_at", "provider", "symptoms", "follow_up"]],
                     hide_index=True, width="stretch", height=150)

with right:
    # ---------- find visits by symptom (access pattern 2) ----------
    st.subheader("Find visits by symptom")
    symptom = st.selectbox("Symptom", db.all_symptoms())
    matches = db.visits_with_symptom(symptom)
    st.caption(f"{len(matches)} visits list \"{symptom}\"")
    st.dataframe(matches, hide_index=True, width="stretch", height=470)
