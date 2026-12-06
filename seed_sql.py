
import os
import random
from datetime import datetime, timedelta
import mysql.connector
from dotenv import load_dotenv
from faker import Faker

load_dotenv()          # reads MYSQL_* settings from .env, so no password in the code
fake = Faker()
conn = mysql.connector.connect(host=os.getenv("MYSQL_HOST"),
                               user=os.getenv("MYSQL_USER"),
                               password=os.getenv("MYSQL_PASSWORD"),
                               database=os.getenv("MYSQL_DATABASE"))
cur = conn.cursor()

# 1. Clear old data so you can re-run the script (children first!)
cur.execute("SET FOREIGN_KEY_CHECKS = 0")
for table in ["appointment_diagnosis", "Appointment", "Patient",
              "Provider", "Diagnosis", "Insurance", "Specialty"]:
    cur.execute(f"TRUNCATE TABLE {table}")
cur.execute("SET FOREIGN_KEY_CHECKS = 1")

# 2. Lookup tables: short hand-written lists
specialties = ["Cardiology", "Pediatrics", "Dermatology", "Orthopedics",
               "Family Medicine", "Neurology", "Endocrinology", "Psychiatry"]
cur.executemany("INSERT INTO specialty (specialty_name) VALUES (%s)",
                [(s,) for s in specialties])

# TODO: Insurance plans (about 5), the same way
insurance_plans = ["Medicare","ACA","HMO","COBRA","Student Plans"]
cur.executemany("INSERT INTO insurance (insurance_plan) VALUES (%s)",
                [(i,) for i in insurance_plans])

# TODO: Diagnosis codes (about 20), e.g. ("I10", "Hypertension"), ("E11.9", "Type 2 diabetes")
diagnosis =  [ ("I10",     "Essential (primary) hypertension"),
    ("I25.10",  "Coronary artery disease without angina"),
    ("I48.91",  "Atrial fibrillation, unspecified"),
    ("E78.5",   "Hyperlipidemia, unspecified"),
    ("E11.9",   "Type 2 diabetes mellitus without complications"),
    ("E03.9",   "Hypothyroidism, unspecified"),
    ("E66.9",   "Obesity, unspecified"),
    ("H66.90",  "Otitis media (ear infection), unspecified"),
    ("J45.909", "Asthma, uncomplicated"),
    ("J06.9",   "Acute upper respiratory infection"),
    ("Z00.00",  "General adult medical exam, no abnormal findings"),
    ("L20.9",   "Atopic dermatitis (eczema), unspecified"),
    ("L70.0",   "Acne vulgaris"),
    ("M54.50",  "Low back pain, unspecified"),
    ("M17.11",  "Primary osteoarthritis, right knee"),
    ("S93.401A","Sprain of right ankle ligament, initial encounter"),
    ("G43.909", "Migraine, unspecified"),
    ("G40.909", "Epilepsy, unspecified"),
    ("F32.9",   "Major depressive disorder, single episode"),
    ("F41.1",   "Generalized anxiety disorder"),
]
cur.executemany("INSERT INTO Diagnosis (diagnosis_code, description_diag) VALUES (%s, %s)",
                diagnosis)

# 3. Patients: generated with Faker
patients = []
for _ in range(150):
    patients.append((
        fake.name(),
        fake.date_of_birth(minimum_age=1, maximum_age=90),
        random.choice(["F", "M", "O"]),  # sex (must pass the CHECK constraint)
        fake.numerify("###-###-####"),   # phone
        fake.unique.email(),             # email is UNIQUE, so no repeats
        random.randint(1, 5),            # insurance_id
    ))
cur.executemany("""INSERT INTO Patient (patient_name, date_of_birth, sex, phone, email, insurance_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""", patients)

# TODO: Providers (about 20), each with a random specialty_id from 1-8
providers = []
for i in range(20):
    providers.append((
        "Dr. " + fake.name(),
        i % 8 + 1,                     # specialty_id: cycle 1-8 so every specialty has providers
    ))
cur.executemany("""INSERT INTO Provider (provider_name, specialty_id)
                   VALUES (%s, %s)""", providers)


# 4. Appointments: spread over the past 6 months + next month
statuses = ["completed"] * 7 + ["cancelled"] * 2 + ["no-show"]  # weighted
appts = []
for _ in range(1500):
    day = datetime.now().date() + timedelta(days=random.randint(-180, 30))
    when = datetime.combine(day, datetime.min.time()) + timedelta(
        hours=random.randint(8, 16), minutes=random.choice([0, 15, 30, 45]))  # clinic hours
    status = "scheduled" if when > datetime.now() else random.choice(statuses)
    appts.append((random.randint(1, 150), random.randint(1, 20), when, status))
cur.executemany("""INSERT INTO Appointment (patient_id, provider_id, date_time, appt_status)
                   VALUES (%s, %s, %s, %s)""", appts)

# 5. Appointment diagnoses: each completed visit gets 1 or 2 diagnosis codes,
#    chosen from the codes that fit the provider's specialty.
#    (This rule lives only in the seed data, not in the schema.)
codes_by_specialty = {
    "Cardiology":      ["I10", "I25.10", "I48.91", "E78.5"],
    "Pediatrics":      ["H66.90", "J45.909", "J06.9", "L20.9"],
    "Dermatology":     ["L20.9", "L70.0"],
    "Orthopedics":     ["M54.50", "M17.11", "S93.401A"],
    "Family Medicine": ["Z00.00", "J06.9", "I10", "E66.9", "M54.50"],
    "Neurology":       ["G43.909", "G40.909"],
    "Endocrinology":   ["E11.9", "E03.9", "E66.9", "E78.5"],
    "Psychiatry":      ["F32.9", "F41.1"],
}
cur.execute("""SELECT a.appt_id, s.specialty_name
               FROM Appointment a
               JOIN Provider p  ON a.provider_id = p.provider_id
               JOIN Specialty s ON p.specialty_id = s.specialty_id
               WHERE a.appt_status = 'completed'""")
links = []
for appt_id, specialty in cur.fetchall():
    options = codes_by_specialty[specialty]
    how_many = min(random.choice([1, 1, 2]), len(options))  # mostly 1
    for code in random.sample(options, k=how_many):
        links.append((appt_id, code))
cur.executemany("""INSERT INTO appointment_diagnosis (appt_id, diagnosis_code)
                   VALUES (%s, %s)""", links)

conn.commit()
print("Seed complete")