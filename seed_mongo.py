import os
import random
from datetime import datetime, timedelta
import mysql.connector
from pymongo import MongoClient, ASCENDING, DESCENDING
from dotenv import load_dotenv

load_dotenv()
db = MongoClient(os.getenv("MONGO_URI"))["patient_data"]   # same name as the MySQL database

# MySQL connection, used to link each visit note to a real completed appointment
sql = mysql.connector.connect(host=os.getenv("MYSQL_HOST"),
                              user=os.getenv("MYSQL_USER"),
                              password=os.getenv("MYSQL_PASSWORD"),
                              database=os.getenv("MYSQL_DATABASE"))

# Clear old data so the script can be re-run
db.vitals_log.drop()
db.visit_notes.drop()

# ---------- vitals_log ----------
# Each patient gets a personal baseline and a slow drift over 6 months,
# so their chart shows a believable trend instead of random zigzags.
vitals = []
for patient_id in range(1, 151):
    base_sys = random.randint(105, 150)          # this patient's usual BP
    base_dia = random.randint(65, 95)
    base_hr = random.randint(60, 90)
    base_glucose = random.choice([95, 105, 140])  # normal, borderline, diabetic
    drift = random.uniform(-15, 15)               # mmHg change over the 6 months
    n = 100                                       # 150 patients x 100 = 15,000 readings
    for i in range(n):
        days_ago = 180 * (n - 1 - i) / (n - 1)    # oldest first, spread over 180 days
        trend = drift * i / (n - 1)               # 0 at the start, full drift at the end
        reading = {
            "patient_id": patient_id,
            "recorded_at": datetime.now() - timedelta(days=days_ago,
                                                      minutes=random.randint(0, 600)),
            "heart_rate": round(base_hr + random.gauss(0, 4)),
            "blood_pressure": {
                "systolic": round(base_sys + trend + random.gauss(0, 5)),
                "diastolic": round(base_dia + trend / 2 + random.gauss(0, 3)),
            },
            "temperature_f": round(random.gauss(98.4, 0.4), 1),
        }
        if random.random() < 0.3:              # only some readings include glucose
            reading["glucose"] = round(base_glucose + random.gauss(0, 10))
        vitals.append(reading)
db.vitals_log.insert_many(vitals)

# ---------- visit_notes ----------
# Symptoms grouped by the specialty that usually sees them
symptoms_by_specialty = {
    "Cardiology":      ["chest pain", "shortness of breath", "palpitations",
                        "swelling in legs", "fatigue"],
    "Pediatrics":      ["fever", "cough", "sore throat", "runny nose",
                        "ear pain", "wheezing", "irritability"],
    "Dermatology":     ["rash", "itching", "dry skin", "acne breakouts"],
    "Orthopedics":     ["back pain", "joint pain", "knee swelling",
                        "limited range of motion"],
    "Family Medicine": ["fever", "fatigue", "cough", "sore throat",
                        "body aches", "nausea", "loss of appetite"],
    "Neurology":       ["headache", "dizziness", "numbness or tingling"],
    "Endocrinology":   ["increased thirst", "frequent urination", "weight gain",
                        "cold intolerance", "fatigue"],
    "Psychiatry":      ["low mood", "anxiety", "trouble sleeping",
                        "difficulty concentrating"],
}

# One note per completed appointment, using that visit's real patient, provider and date
cur = sql.cursor()
cur.execute("""SELECT a.appt_id, a.patient_id, a.provider_id, a.date_time, s.specialty_name
               FROM appointment a
               JOIN provider p  ON a.provider_id = p.provider_id
               JOIN specialty s ON p.specialty_id = s.specialty_id
               WHERE a.appt_status = 'completed'""")

notes = []
for appt_id, patient_id, provider_id, date_time, specialty in cur.fetchall():
    options = symptoms_by_specialty[specialty]
    note = {
        "appt_id": appt_id,
        "patient_id": patient_id,
        "provider_id": provider_id,
        "created_at": date_time,
        "symptoms": random.sample(options, k=random.randint(1, min(3, len(options)))),
        "note": "Patient seen for routine evaluation.",
    }
    if random.random() < 0.4:              # ~40% need a follow-up
        note["follow_up"] = {
            "needed": True,
            "weeks": random.choice([1, 2, 4, 6, 12]),
            "reason": random.choice(["recheck symptoms", "review lab results",
                                     "medication adjustment", "post-procedure check"]),
        }
    notes.append(note)
db.visit_notes.insert_many(notes)

# ---------- index ----------
# Access pattern 1: one patient's vitals, newest first (trend chart)
db.vitals_log.create_index([("patient_id", ASCENDING), ("recorded_at", DESCENDING)])
# Access pattern 2: all visits with a given symptom.
# symptoms is an array, so this is a multikey index (one entry per symptom).
db.visit_notes.create_index([("symptoms", ASCENDING)])

print("Vitals:", db.vitals_log.count_documents({}))
print("Notes:", db.visit_notes.count_documents({}))
