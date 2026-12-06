"""Clinic Manager: Streamlit entry point and page menu.

Run with:  streamlit run app.py
Each page lives in views/. All database queries live in db.py.
"""
import streamlit as st

st.set_page_config(page_title="Clinic Manager", layout="wide")

nav = st.navigation([
    st.Page("views/patients.py", title="Patients", default=True),
    st.Page("views/appointments.py", title="Appointments"),
    st.Page("views/health.py", title="Patient health"),
])
nav.run()
