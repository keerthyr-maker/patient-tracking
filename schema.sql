-- Clinic Manager: relational schema (MySQL 8)
-- Run with:  mysql -u root -p < schema.sql
-- Then fill it with:  python3 seed_sql.py

DROP DATABASE IF EXISTS patient_data;
CREATE DATABASE patient_data;
USE patient_data;

-- Lookup tables --------------------------------------------------------------

CREATE TABLE insurance (
    insurance_id   INT AUTO_INCREMENT PRIMARY KEY,
    insurance_plan VARCHAR(100) NOT NULL UNIQUE          -- no duplicate plan names
);

CREATE TABLE specialty (
    specialty_id   INT AUTO_INCREMENT PRIMARY KEY,
    specialty_name VARCHAR(50) NOT NULL UNIQUE           -- no duplicate specialty names
);

CREATE TABLE diagnosis (
    diagnosis_code   VARCHAR(10) PRIMARY KEY,            -- ICD-10 code, e.g. 'I10'
    description_diag VARCHAR(100) NOT NULL
);

-- Core entities --------------------------------------------------------------

CREATE TABLE patient (
    patient_id    INT AUTO_INCREMENT PRIMARY KEY,
    patient_name  VARCHAR(50)  NOT NULL,
    date_of_birth DATE         NOT NULL,                 -- was DATETIME; a birthday has no time
    sex           CHAR(1)      NOT NULL,
    phone         VARCHAR(20),
    email         VARCHAR(100) UNIQUE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,    -- "deactivate" instead of deleting records
    insurance_id  INT          NOT NULL,
    CONSTRAINT chk_patient_sex CHECK (sex IN ('F', 'M', 'O')),
    FOREIGN KEY (insurance_id) REFERENCES insurance(insurance_id)
);

CREATE TABLE provider (
    provider_id   INT AUTO_INCREMENT PRIMARY KEY,
    provider_name VARCHAR(50) NOT NULL,
    specialty_id  INT         NOT NULL,
    FOREIGN KEY (specialty_id) REFERENCES specialty(specialty_id)
);

-- A patient's visit with a provider.
-- ON DELETE RESTRICT: a patient or provider who still has appointments cannot be deleted.
CREATE TABLE appointment (
    appt_id     INT AUTO_INCREMENT PRIMARY KEY,
    patient_id  INT         NOT NULL,
    provider_id INT         NOT NULL,
    date_time   DATETIME    NOT NULL,
    appt_status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    CONSTRAINT chk_appt_status
        CHECK (appt_status IN ('scheduled', 'completed', 'cancelled', 'no-show')),
    FOREIGN KEY (patient_id)  REFERENCES patient(patient_id)   ON DELETE RESTRICT,
    FOREIGN KEY (provider_id) REFERENCES provider(provider_id) ON DELETE RESTRICT,
    INDEX idx_appt_date (date_time)                      -- supports date-range filters
);

-- Many-to-many: one appointment can have several diagnoses,
-- and one diagnosis appears in many appointments.
-- If an appointment is deleted, its diagnosis links go with it.
CREATE TABLE appointment_diagnosis (
    appt_id        INT         NOT NULL,
    diagnosis_code VARCHAR(10) NOT NULL,
    PRIMARY KEY (appt_id, diagnosis_code),               -- same diagnosis can't be added twice
    FOREIGN KEY (appt_id)        REFERENCES appointment(appt_id) ON DELETE CASCADE,
    FOREIGN KEY (diagnosis_code) REFERENCES diagnosis(diagnosis_code)
);
