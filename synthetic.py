"""Build a small synthetic OMOP projection. Person and site identifiers are fictional."""
import csv
import random
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CUTOFF = date(2025, 12, 31)
EHR = 32817
T1D = 201254
# The generator never reads a mapping to decide which answer to emit.
FORMS = {
    "v1": ("v1.cgm", "v1.pen", ("Yes", "No", "Unknown")),
    "v2": ("v2.sensor", "v2.pen", ("Y", "N", "U")),
}
MAX_SITES = 16
SITE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
SITE_COLUMNS = {"site", "form", "activation_eur", "capacity_90d", "people",
                "answer_probability", "yes_probability"}
RULE_COLUMNS = {"item", "raw", "normalized"}


def read_csv(name):
    with (ROOT / "inputs" / name).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        columns = reader.fieldnames or []
        expected = {"sites.csv": SITE_COLUMNS, "survey_rules.csv": RULE_COLUMNS}.get(name)
        if not columns or len(columns) != len(set(columns)) or (expected and set(columns) != expected):
            raise ValueError(f"{name}: missing, duplicate or unexpected column")
        rows = []
        for row in reader:
            if None in row or any(not (value or "").strip() for value in row.values()):
                raise ValueError(f"{name}:{reader.line_num}: expected one value per column")
            rows.append(row)
        return rows


def validate_site_ids(sites):
    if not 1 <= len(sites) <= MAX_SITES:
        raise ValueError(f"Expected 1 to {MAX_SITES} sites")
    ids = set()
    for spec in sites:
        site = spec.get("site")
        if not isinstance(site, str) or not SITE_ID.fullmatch(site):
            raise ValueError(f"Invalid site ID {site!r}. Use {SITE_ID.pattern}")
        if site in ids:
            raise ValueError(f"Duplicate site ID {site}")
        ids.add(site)
    return ids


def whole_number(value, field, minimum=0):
    """Accept a Python integer or a decimal field from the input CSV."""
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < minimum:
        raise ValueError(f"{field} must be an integer of at least {minimum}")
    return value


def validate_sites(sites):
    validate_site_ids(sites)
    for spec in sites:
        name = spec["site"]
        if spec.get("form") not in FORMS:
            raise ValueError(f"Site {name}: unsupported survey form")
        for field in ("people", "capacity_90d", "activation_eur"):
            whole_number(spec.get(field), f"Site {name}: {field}", 1 if field == "activation_eur" else 0)
        for field in ("answer_probability", "yes_probability"):
            try:
                probability = float(spec[field])
            except (TypeError, ValueError, KeyError):
                raise ValueError(f"Site {name}: invalid {field}") from None
            if not 0 <= probability <= 1:
                raise ValueError(f"Site {name}: {field} must be between 0 and 1")


def validate_rules(rules):
    """Missing rules are intentional in some experiments. Invalid rules are not."""
    expected = {(item, raw): state for item, _, answers in FORMS.values()
                for raw, state in zip(answers, ("yes", "no", "unknown"))}
    seen = set()
    for rule in rules:
        key = (rule["item"], rule["raw"])
        if key in seen:
            raise ValueError(f"Duplicate survey rule for {key}")
        if key not in expected or rule["normalized"] != expected[key]:
            raise ValueError(f"Invalid survey rule for {key}: check the synthetic instrument")
        seen.add(key)


def blank_database():
    rules = read_csv("survey_rules.csv")
    validate_rules(rules)
    db = sqlite3.connect(":memory:")
    try:
        db.executescript((ROOT / "sql/schema.sql").read_text(encoding="utf-8"))
        db.executemany("INSERT INTO survey_rule VALUES (:item, :raw, :normalized)", rules)
    except Exception:
        db.close()
        raise
    return db


def day(days_ago):
    return (CUTOFF - timedelta(days=days_ago)).isoformat()


def generate(sites, seed=17):
    validate_sites(sites)
    db = blank_database()
    try:
        _populate(db, sites, seed)
    except Exception:
        db.close()
        raise
    return db


def _populate(db, sites, seed):
    pid = 0
    for sid, site in enumerate(sites, 1):
        name = site["site"]
        rng = random.Random(f"{seed}/{name}")
        db.execute("INSERT INTO care_site VALUES (?,?)", (sid, name))
        question, pen, (yes, no, unknown) = FORMS[site["form"]]
        answer_probability = float(site["answer_probability"])
        yes_probability = float(site["yes_probability"])
        for _ in range(int(site["people"])):
            pid += 1
            birth = CUTOFF.year - rng.randint(12, 80)
            db.execute("INSERT INTO person VALUES (?,0,?,0,0,?)", (pid, birth, sid))
            start = day(450 if rng.random() < .92 else 180)
            db.execute("INSERT INTO observation_period VALUES (?,?,?,?,?)",
                       (pid, pid, start, day(0), EHR))
            history = [rng.randint(15, 74)]
            if rng.random() < .81:
                history.append(rng.randint(80, 175))
            if rng.random() < .15:
                history.append(history[-1])  # Same-day duplicates do not confirm another day.
            for lag in history:
                db.execute("INSERT INTO condition_occurrence VALUES (NULL,?,?,?,?)",
                           (pid, T1D, day(lag), EHR))
            when = day(rng.randint(0, 89))
            values = [(pen, yes if rng.random() < .47 else no)]
            if rng.random() < answer_probability:
                answer = yes if rng.random() < yes_probability else no
                values.append((question, answer))
            elif rng.random() < .55:
                values.append((question, unknown))
            for item, response in values:
                db.execute("INSERT INTO observation VALUES (NULL,?,0,?,?,?,?)",
                           (pid, when, EHR, item, response))
    db.commit()


def prescreen(db, both):
    sql = (ROOT / "sql/prescreen.sql").read_text(encoding="utf-8")
    return db.execute(sql, {"cutoff": day(0), "both": int(both)}).fetchall()
