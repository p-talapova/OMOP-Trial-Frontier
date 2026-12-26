-- SQLite projection of the OMOP CDM 5.4 fields used in this example.
-- Synthetic data only. No distributed vocabularies or external data imports.
PRAGMA foreign_keys = ON;
CREATE TABLE care_site (
    care_site_id INTEGER PRIMARY KEY, care_site_name TEXT NOT NULL UNIQUE
);
CREATE TABLE person (
    person_id INTEGER PRIMARY KEY, gender_concept_id INTEGER NOT NULL,
    year_of_birth INTEGER NOT NULL, race_concept_id INTEGER NOT NULL,
    ethnicity_concept_id INTEGER NOT NULL, care_site_id INTEGER NOT NULL REFERENCES care_site
);
CREATE TABLE observation_period (
    observation_period_id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES person,
    observation_period_start_date TEXT NOT NULL, observation_period_end_date TEXT NOT NULL,
    period_type_concept_id INTEGER NOT NULL
);
CREATE TABLE condition_occurrence (
    condition_occurrence_id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES person,
    condition_concept_id INTEGER NOT NULL, condition_start_date TEXT NOT NULL,
    condition_type_concept_id INTEGER NOT NULL
);
CREATE TABLE observation (
    observation_id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES person,
    observation_concept_id INTEGER NOT NULL, observation_date TEXT NOT NULL,
    observation_type_concept_id INTEGER NOT NULL,
    observation_source_value TEXT NOT NULL, value_source_value TEXT
);
CREATE INDEX idx_period ON observation_period(person_id);
CREATE INDEX idx_condition ON condition_occurrence(person_id, condition_start_date);
CREATE INDEX idx_observation ON observation(person_id, observation_date);
-- Study-specific dictionary, outside the CDM.
CREATE TABLE survey_rule (
    item TEXT NOT NULL, raw TEXT NOT NULL,
    normalized TEXT NOT NULL CHECK (normalized IN ('yes','no','unknown')),
    PRIMARY KEY (item, raw)
);
