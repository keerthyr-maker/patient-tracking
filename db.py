"""Data-access layer: every MySQL and MongoDB query lives here.

The Streamlit pages only call these functions and never write SQL or Mongo
queries themselves, so the UI and the database logic stay separate.
"""
import os
from datetime import datetime

import mysql.connector
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()


# ---------- connections ----------

def get_sql():
    """Open a new MySQL connection (cheap locally; avoids stale connections)."""
    return mysql.connector.connect(host=os.getenv("MYSQL_HOST"),
                                   user=os.getenv("MYSQL_USER"),
                                   password=os.getenv("MYSQL_PASSWORD"),
                                   database=os.getenv("MYSQL_DATABASE"))


@st.cache_resource
def get_mongo():
    """One shared MongoDB client for the whole app (Atlas connections are slow to open)."""
    return MongoClient(os.getenv("MONGO_URI"))["patient_data"]


def sql_df(query, params=()):
    """Run a SELECT and return the rows as a pandas DataFrame."""
    conn = get_sql()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(query, params)
        return pd.DataFrame(cur.fetchall())
    finally:
        conn.close()


# ---------- patients ----------

def insurance_plans():
    """All insurance plan names, for the filter dropdown."""
    df = sql_df("SELECT insurance_plan FROM insurance ORDER BY insurance_plan")
    return df["insurance_plan"].tolist()


def search_patients(name="", plan=None, active_only=True):
    """Patients matching a name search and optional insurance filter.

    Joins patient + insurance + appointment (3 tables) and counts each
    patient's completed visits and their most recent visit date.
    """
    query = """
        SELECT p.patient_id, p.patient_name, p.date_of_birth, p.sex,
               i.insurance_plan,
               COUNT(a.appt_id)  AS completed_visits,
               MAX(a.date_time)  AS last_visit
        FROM patient p
        JOIN insurance i        ON p.insurance_id = i.insurance_id
        LEFT JOIN appointment a ON a.patient_id = p.patient_id
                               AND a.appt_status = 'completed'
        WHERE p.patient_name LIKE %s
    """
    params = [f"%{name}%"]
    if plan:
        query += " AND i.insurance_plan = %s"
        params.append(plan)
    if active_only:
        query += " AND p.is_active = TRUE"
    query += " GROUP BY p.patient_id ORDER BY p.patient_name"
    return sql_df(query, params)


def visits_by_specialty(start_date, end_date, name="", plan=None, active_only=True):
    """Completed visits per specialty between two dates (inclusive),
    counting only patients that match the same filters as search_patients().

    Joins specialty + provider + appointment + patient + insurance (5 tables).
    Specialties with no matching visits still appear, with 0, because the
    filters sit inside the LEFT JOIN instead of the WHERE clause.
    """
    patient_filter = "pt.patient_name LIKE %s"
    params = [start_date, end_date, f"%{name}%"]
    if plan:
        patient_filter += " AND i.insurance_plan = %s"
        params.append(plan)
    if active_only:
        patient_filter += " AND pt.is_active = TRUE"

    query = f"""
        SELECT s.specialty_name AS specialty,
               COUNT(pt.patient_id) AS visits
        FROM specialty s
        LEFT JOIN provider p    ON p.specialty_id = s.specialty_id
        LEFT JOIN appointment a ON a.provider_id = p.provider_id
                               AND a.appt_status = 'completed'
                               AND DATE(a.date_time) BETWEEN %s AND %s
        LEFT JOIN (patient pt JOIN insurance i ON pt.insurance_id = i.insurance_id)
                                ON pt.patient_id = a.patient_id
                               AND {patient_filter}
        GROUP BY s.specialty_name
        ORDER BY visits DESC
    """
    return sql_df(query, params)


# ---------- appointments ----------

def providers():
    """All providers with their specialty, for dropdowns."""
    return sql_df("""
        SELECT p.provider_id, p.provider_name, p.specialty_id, s.specialty_name
        FROM provider p
        JOIN specialty s ON p.specialty_id = s.specialty_id
        ORDER BY p.provider_name
    """)


def upcoming_appointments(start_date, end_date, provider_id=None):
    """Scheduled appointments in a date range, optionally for one provider.

    Joins appointment + patient + provider + specialty (4 tables).
    """
    query = """
        SELECT a.appt_id, a.date_time, pt.patient_name,
               p.provider_name, s.specialty_name AS specialty
        FROM appointment a
        JOIN patient pt  ON a.patient_id = pt.patient_id
        JOIN provider p  ON a.provider_id = p.provider_id
        JOIN specialty s ON p.specialty_id = s.specialty_id
        WHERE a.appt_status = 'scheduled'
          AND DATE(a.date_time) BETWEEN %s AND %s
    """
    params = [start_date, end_date]
    if provider_id:
        query += " AND a.provider_id = %s"
        params.append(int(provider_id))
    query += " ORDER BY a.date_time"
    return sql_df(query, params)


def get_appointment(appt_id):
    """One appointment with patient, provider and specialty details, or None."""
    df = sql_df("""
        SELECT a.appt_id, a.date_time, a.appt_status, a.provider_id,
               pt.patient_name, p.provider_name, p.specialty_id,
               s.specialty_name
        FROM appointment a
        JOIN patient pt  ON a.patient_id = pt.patient_id
        JOIN provider p  ON a.provider_id = p.provider_id
        JOIN specialty s ON p.specialty_id = s.specialty_id
        WHERE a.appt_id = %s
    """, (int(appt_id),))
    return None if df.empty else df.iloc[0]


def _update(query, params):
    """Run an UPDATE, commit it, and return how many rows changed.

    IDs coming from pandas are numpy ints, which mysql-connector can't send,
    so the callers convert them with int() first.
    """
    conn = get_sql()
    try:
        cur = conn.cursor()
        cur.execute(query, params)
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def cancel_appointment(appt_id):
    """Cancel a scheduled appointment. Returns True if it changed."""
    return _update("""UPDATE appointment SET appt_status = 'cancelled'
                      WHERE appt_id = %s AND appt_status = 'scheduled'""",
                   (int(appt_id),)) == 1


def reassign_provider(appt_id, new_provider_id):
    """Move a scheduled appointment to another provider. Returns True if it changed."""
    return _update("""UPDATE appointment SET provider_id = %s
                      WHERE appt_id = %s AND appt_status = 'scheduled'""",
                   (int(new_provider_id), int(appt_id))) == 1


def mark_no_show(appt_id):
    """Mark a scheduled appointment from today or earlier as a no-show.
    Returns True if it changed. Future appointments can't be no-shows yet."""
    return _update("""UPDATE appointment SET appt_status = 'no-show'
                      WHERE appt_id = %s AND appt_status = 'scheduled'
                        AND DATE(date_time) <= CURDATE()""",
                   (int(appt_id),)) == 1


def no_show_rate_by_provider():
    """Percent of each provider's attended-or-missed appointments that were no-shows.

    Total = completed + no-show. Cancelled visits are left out, because the
    patient told the clinic ahead of time.
    Joins appointment + provider + specialty (3 tables).
    """
    df = sql_df("""
        SELECT CONCAT(p.provider_name, ' (', s.specialty_name, ')') AS provider,
               SUM(a.appt_status = 'no-show')                       AS no_shows,
               COUNT(*)                                             AS past_appts,
               ROUND(100 * SUM(a.appt_status = 'no-show') / COUNT(*), 1)
                                                                    AS no_show_pct
        FROM appointment a
        JOIN provider p  ON a.provider_id = p.provider_id
        JOIN specialty s ON p.specialty_id = s.specialty_id
        WHERE a.appt_status IN ('completed', 'no-show')
        GROUP BY p.provider_id
        ORDER BY no_show_pct DESC
    """)
    df["no_show_pct"] = df["no_show_pct"].astype(float)   # MySQL returns DECIMAL
    df["no_shows"] = df["no_shows"].astype(int)
    return df


# ---------- patient health (MongoDB) ----------

def patient_options():
    """Active patients (id and name), for the patient picker."""
    return sql_df("""SELECT patient_id, patient_name FROM patient
                     WHERE is_active = TRUE ORDER BY patient_name""")


def patient_vitals(patient_id):
    """One patient's vitals, newest first.

    Access pattern 1: uses the {patient_id: 1, recorded_at: -1} index, which
    finds this patient's readings already sorted by date.
    """
    docs = get_mongo().vitals_log.find(
        {"patient_id": int(patient_id)},
        {"_id": 0},
    ).sort("recorded_at", -1)
    rows = [{"recorded_at": d["recorded_at"],
             "systolic": d["blood_pressure"]["systolic"],
             "diastolic": d["blood_pressure"]["diastolic"],
             "heart_rate": d["heart_rate"],
             "temperature_f": d["temperature_f"],
             "glucose": d.get("glucose")}          # only some readings have glucose
            for d in docs]
    return pd.DataFrame(rows)


def add_vitals(patient_id, systolic, diastolic, heart_rate, temperature_f, glucose=None):
    """Save a new vitals reading for a patient, timestamped now."""
    reading = {
        "patient_id": int(patient_id),
        "recorded_at": datetime.now(),
        "heart_rate": int(heart_rate),
        "blood_pressure": {"systolic": int(systolic), "diastolic": int(diastolic)},
        "temperature_f": float(temperature_f),
    }
    if glucose:                                    # leave the field out if not measured
        reading["glucose"] = int(glucose)
    get_mongo().vitals_log.insert_one(reading)


def patient_notes(patient_id):
    """One patient's visit notes, newest first."""
    docs = get_mongo().visit_notes.find(
        {"patient_id": int(patient_id)}, {"_id": 0}
    ).sort("created_at", -1)
    return pd.DataFrame(_flatten_note(d) for d in docs)


def all_symptoms():
    """Every symptom that appears in any visit note (read from the symptoms index)."""
    return sorted(get_mongo().visit_notes.distinct("symptoms"))


def visits_with_symptom(symptom):
    """Visit notes that list a symptom, with patient names from MySQL.

    Access pattern 2: uses the multikey {symptoms: 1} index, so MongoDB jumps
    straight to the matching notes instead of scanning every note.
    """
    docs = list(get_mongo().visit_notes.find(
        {"symptoms": symptom}, {"_id": 0}
    ).sort("created_at", -1))
    df = pd.DataFrame(_flatten_note(d) for d in docs)
    if df.empty:
        return df
    # Look up the patient names in MySQL (the notes only store patient_id)
    ids = [int(i) for i in df["patient_id"].unique()]
    marks = ", ".join(["%s"] * len(ids))
    names = sql_df(f"SELECT patient_id, patient_name FROM patient "
                   f"WHERE patient_id IN ({marks})", ids)
    df = df.merge(names, on="patient_id", how="left")
    return df[["created_at", "patient_name", "symptoms", "follow_up", "appt_id"]]


def _flatten_note(d):
    """Turn a visit-note document into one flat table row."""
    fu = d.get("follow_up")
    return {"created_at": d["created_at"],
            "appt_id": d["appt_id"],
            "patient_id": d["patient_id"],
            "provider_id": d.get("provider_id"),
            "symptoms": ", ".join(d["symptoms"]),
            "follow_up": f"{fu['weeks']} wk: {fu['reason']}" if fu else "",
            "note": d["note"]}
