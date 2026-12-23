"""
Deterministic Synthetic Dataset Generator
Generates realistic multi-term university marks & attendance CSVs with
controlled, documented data-quality anomalies for ETL audit testing.

Scale:
  - 120 Students across 3 Departments (CSE, ECE, IT) & 2 Sections (A, B)
  - 5 Core Subjects (Internal 30 + External 70 = 100 max marks)
  - 2 Terms: 2025-S3 (Previous) & 2026-S4 (Current)
  - 1,200 clean marks rows (+ duplicates, orphans, corrupt/absent tokens)
  - 240 clean attendance rows (+ duplicates, >100% cap violations, casing issues)
"""
from __future__ import annotations

import argparse
import os
import numpy as np
import pandas as pd

SEED = 202612

FIRST_NAMES = [
    "Aarav", "Rohan", "Rahul", "Vivaan", "Kabir", "Ishaan", "Krishna", "Sai",
    "Kiara", "Dev", "Akash", "Vihaan", "Neha", "Divya", "Kritika", "Saanvi",
    "Varun", "Meera", "Sneha", "Vikram", "Ira", "Swati", "Ayaan", "Manish",
    "Aadhya", "Ananya", "Arjun", "Siddharth", "Priya", "Tanvi", "Karan", "Nikhil",
    "Riya", "Shreya", "Aditi", "Harsh", "Yash", "Pooja", "Nandini", "Gaurav",
    "Ritika", "Samarth", "Bhavna", "Chirag", "Deepak", "Esha", "Farhan", "Gauri",
    "Himanshu", "Jahnvi", "Kartik", "Lavanya", "Mohit", "Nisha", "Omkar", "Pranav",
    "Qasim", "Radhika", "Sahil", "Tarun", "Udit", "Vaishali", "Zoya", "Abhishek",
]

LAST_NAMES = [
    "Sharma", "Verma", "Joshi", "Reddy", "Kumar", "Mishra", "Iyer", "Gupta",
    "Bhat", "Chopra", "Bose", "Mehta", "Malhotra", "Desai", "Singh", "Kulkarni",
    "Nair", "Patel", "Rao", "Kapoor", "Chauhan", "Yadav", "Pandey", "Tiwari",
    "Saxena", "Bansal", "Agarwal", "Khatri", "Menon", "Pillai", "Dubey", "Soni",
]

SUBJECTS = [
    ("CS401", "Database Management Systems", 4, "Dr. Kavita Rao", "2026-05-12"),
    ("CS402", "Python & Data Analytics", 4, "Prof. Rajesh Verma", "2026-05-14"),
    ("CS403", "Operating Systems", 4, "Dr. Sanjay Kulkarni", "2026-05-16"),
    ("CS404", "Computer Networks", 3, "Prof. Meenakshi Iyer", "2026-05-18"),
    ("CS405", "Engineering Mathematics IV", 3, "Dr. Amitava Bose", "2026-05-20"),
]

PREV_DATES = {
    "CS401": "2025-11-12",
    "CS402": "2025-11-14",
    "CS403": "2025-11-16",
    "CS404": "2025-11-18",
    "CS405": "2025-11-20",
}

ADVISORS = {
    ("CSE", "A"): "Dr. Kavita Rao",
    ("CSE", "B"): "Prof. Rajesh Verma",
    ("ECE", "A"): "Dr. Sanjay Kulkarni",
    ("ECE", "B"): "Prof. Meenakshi Iyer",
    ("IT", "A"): "Dr. Amitava Bose",
    ("IT", "B"): "Dr. Sunita Deshmukh",
}


def clamp_int(val: float, lo: int, hi: int) -> int:
    return int(max(lo, min(hi, round(val))))


def split_internal_external(total: int, rng: np.random.Generator) -> tuple[int, int]:
    """Split a total mark [0, 100] realistically into internal [0, 30] and external [0, 70]."""
    ideal_int = total * 0.30 + rng.normal(0, 1.8)
    internal = clamp_int(ideal_int, max(0, total - 70), min(30, total))
    external = total - internal
    return internal, external


def build_students(rng: np.random.Generator) -> list[dict]:
    students = []
    depts = ["CSE", "ECE", "IT"]
    idx = 0
    for d in depts:
        for sec in ["A", "B"]:
            for _ in range(20):
                idx += 1
                sid = f"STU{100 + idx}"
                fn = FIRST_NAMES[(idx - 1) % len(FIRST_NAMES)]
                ln = LAST_NAMES[((idx - 1) * 7 + (idx // 8)) % len(LAST_NAMES)]
                students.append({
                    "student_id": sid,
                    "student_name": f"{fn} {ln}",
                    "department": d,
                    "section": sec,
                    "batch_year": "2024",
                    "faculty_advisor": ADVISORS[(d, sec)],
                    "email": f"{fn.lower()}.{ln.lower()}.{idx}@university.edu",
                })
    # Lock memorable names for showcase edge-case students
    overrides = {
        "STU101": "Aarav Sharma",
        "STU102": "Vivaan Verma",
        "STU104": "Vihaan Gupta",
        "STU106": "Sai Kumar",
        "STU108": "Ayaan Iyer",
        "STU109": "Krishna Reddy",
        "STU110": "Ishaan Joshi",
        "STU113": "Saanvi Bhat",
        "STU115": "Kiara Mishra",
        "STU119": "Ira Malhotra",
        "STU120": "Meera Bose",
        "STU126": "Varun Kumar",
        "STU131": "Sneha Mehta",
        "STU141": "Rohan Sharma",
        "STU144": "Vikram Gupta",
        "STU149": "Akash Reddy",
        "STU158": "Kritika Chopra",
        "STU163": "Neha Bhat",
        "STU178": "Divya Chopra",
        "STU181": "Rahul Sharma",
        "STU182": "Kabir Verma",
        "STU196": "Swati Desai",
        "STU205": "Manish Singh",
        "STU212": "Aadhya Kulkarni",
    }
    for s in students:
        if s["student_id"] in overrides:
            s["student_name"] = overrides[s["student_id"]]
            parts = s["student_name"].lower().split()
            num = s["student_id"].replace("STU", "")
            s["email"] = f"{parts[0]}.{parts[1]}.{num}@university.edu"
    return students


def generate_datasets(out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(SEED)
    students = build_students(rng)

    # Subject difficulty adjustments (CS403 Operating Systems is hardest)
    subj_offset = {
        "CS401": +3.0,
        "CS402": +2.0,
        "CS403": -5.5,
        "CS404": -0.5,
        "CS405": -1.0,
    }
    dept_offset = {"CSE": +2.5, "ECE": +0.5, "IT": -1.5}

    # Exact edge-case marks for current term (2026-S4)
    # Ensures Rank #1 tie (465), Rank #3 tie (445), Rank #5 tie (432),
    # boundary 400 (80.00%) & 200 (40.00%), single-subject fails, low-att detentions
    exact_curr_marks = {
        "STU101": [95, 94, 92, 91, 93],   # 465 -> 93.0% A+ RANK 1 (TIE)
        "STU141": [93, 96, 90, 92, 94],   # 465 -> 93.0% A+ RANK 1 (TIE)
        "STU181": [88, 91, 89, 90, 87],   # 445 -> 89.0% A  RANK 3 (TIE)
        "STU102": [90, 89, 88, 87, 91],   # 445 -> 89.0% A  RANK 3 (TIE)
        "STU182": [86, 88, 85, 86, 87],   # 432 -> 86.4% A  RANK 5 (TIE)
        "STU122": [87, 86, 85, 89, 85],   # 432 -> 86.4% A  RANK 5 (TIE)
        "STU110": [80, 80, 80, 80, 80],   # 400 -> 80.0% A  boundary
        "STU109": [40, 40, 40, 40, 40],   # 200 -> 40.0% D  boundary
        "STU104": [86, 84, 85, 88, 82],   # 425 -> 85.0% DETAINED (att 68.33%, medical 0)
        "STU108": [82, 80, 79, 81, 83],   # 405 -> 81.0% DETAINED (att 65.00%, medical 2)
        "STU119": [72, 74, 68, 71, 72],   # 357 -> 71.4% DETAINED (att 60.00%, medical 0)
        "STU158": [74, 70, 79, 75, 69],   # 367 -> 73.4% DETAINED (att 74.17%, 1 cls short! med 3 -> recovers!)
        "STU163": [79, 81, 76, 78, 76],   # 390 -> 78.0% DETAINED (att 73.33%, 2 cls short! med 4 -> recovers!)
        "STU178": [86, 87, 72, 71, 86],   # 402 -> 80.4% DETAINED (att 57.50%, med 0)
        "STU196": [78, 76, 75, 80, 78],   # 387 -> 77.4% DETAINED (att 62.50%, med 5)
        "STU205": [62, 60, 58, 63, 61],   # 304 -> 60.8% DETAINED (att 67.50%, med 2)
        "STU212": [77, 76, 74, 78, 77],   # 382 -> 76.4% DETAINED (att 72.50%, med 4 -> recovers!)
        "STU113": [65, 62, 34, 58, 61],   # 280 -> 56.0% FAIL (single subject CS403=34)
        "STU126": [37, 33, 27, 31, 30],   # 158 -> 31.6% FAIL (academic + att 70.0%)
        "STU120": [64, 61, 63, 72, 65],   # 325 -> 65.0% PASS (raw att 124/120 -> capped 100%)
        "STU131": [48, 64, 78, 57, 51],   # CS403 injected as 108 -> clamped to 100!
        "STU144": [49, 46, 30, 61, 53],   # CS403 injected as -12 -> clamped to 0!
        "STU106": [78, 70, 74, 71, 76],   # CS402 injected as 'AB'
        "STU115": [65, 68, 60, 70, 62],   # CS403 injected as 'ABSENT'
        "STU128": [82, 79, 80, 75, 77],   # CS404 injected as '' (blank)
        "STU149": [54, 59, 51, 55, 58],   # CS405 injected as '-1'
        "STU168": [72, 70, 69, 68, 74],   # CS402 injected as 'NA'
        "STU191": [66, 63, 61, 64, 65],   # CS403 injected as 'N/A'
        "STU155": [71, 68, 70, 67, 73],   # CS404 injected as 'ERR' (corrupt non-numeric -> quarantined!)
        "STU174": [68, 71, 64, 66, 70],   # CS405 valid numeric string '70%' -> cleaned!
    }

    exact_curr_att = {
        "STU101": (120, 114, 0),   # 95.00%
        "STU141": (120, 108, 0),   # 90.00%
        "STU181": (120, 111, 0),   # 92.50%
        "STU102": (120, 105, 0),   # 87.50%
        "STU182": (120, 111, 0),   # 92.50%
        "STU122": (120, 106, 0),   # 88.33%
        "STU110": (120, 109, 0),   # 90.83%
        "STU109": (120, 100, 0),   # 83.33%
        "STU104": (120, 82,  0),   # 68.33%
        "STU108": (120, 78,  2),   # 65.00%
        "STU119": (120, 72,  0),   # 60.00%
        "STU158": (120, 89,  3),   # 74.17% -> with med 3 => 76.67%
        "STU163": (120, 88,  4),   # 73.33% -> with med 4 => 76.67%
        "STU178": (120, 69,  0),   # 57.50%
        "STU196": (120, 75,  5),   # 62.50%
        "STU205": (120, 81,  2),   # 67.50%
        "STU212": (120, 87,  4),   # 72.50% -> with med 4 => 75.83%
        "STU113": (120, 109, 0),   # 90.83%
        "STU126": (120, 84,  0),   # 70.00%
        "STU120": (120, 124, 0),   # 103.33% -> capped to 120/120 (100.00%)
        "STU131": (120, 91,  0),   # 75.83%
        "STU144": (120, 106, 0),   # 88.33%
        "STU106": (120, 103, 0),   # 85.83%
        "STU115": (120, 116, 0),   # 96.67%
        "STU128": (120, 91,  0),   # 75.83%
        "STU149": (120, 113, 0),   # 94.17%
        "STU168": (120, 101, 0),   # 84.17%
        "STU191": (120, 97,  0),   # 80.83%
        "STU155": (120, 102, 0),   # 85.00%
        "STU174": (120, 104, 0),   # 86.67%
    }

    marks_rows = []
    att_rows = []

    # Generate latent ability so Sem-3 and Sem-4 are realistically correlated
    for s in students:
        sid = s["student_id"]
        dept = s["department"]
        ability = rng.normal(69.5 + dept_offset[dept], 11.5)
        att_base = rng.normal(86.5, 6.8)

        # ---- Previous Term: 2025-S3 ----
        prev_total_cls = 115
        prev_attended = clamp_int(prev_total_cls * np.clip(att_base - rng.uniform(0.5, 3.0), 58, 99) / 100.0, 62, 114)
        prev_med = int(rng.choice([0, 0, 0, 1, 2, 3], p=[0.62, 0.10, 0.08, 0.10, 0.06, 0.04]))
        if sid in {"STU101", "STU141"}:
            prev_attended = 107
        if sid in {"STU104", "STU108", "STU158", "STU163", "STU178"}:
            prev_attended = clamp_int(prev_total_cls * rng.uniform(0.68, 0.77), 78, 89)
            prev_med = 2
        att_rows.append({
            "student_id": sid,
            "term_id": "2025-S3",
            "academic_year": "2025-26",
            "semester": "Sem-3",
            "total_classes": str(prev_total_cls),
            "classes_attended": str(prev_attended),
            "medical_leave_approved": str(prev_med),
        })

        for code, sname, credits, _, _ in SUBJECTS:
            # Sem-3 slightly lower on average to show realistic Sem-4 improvement trend
            raw_score = clamp_int(ability - 2.0 + subj_offset[code] + rng.normal(0, 6.5), 26, 98)
            if sid == "STU101":
                raw_score = clamp_int(rng.normal(90, 2.2), 86, 95)
            elif sid == "STU141":
                raw_score = clamp_int(rng.normal(89, 2.5), 85, 94)
            elif sid == "STU126":
                raw_score = clamp_int(rng.normal(35, 4.0), 25, 42)
            # Keep Sem-3 clean except a few subtle casing anomalies
            int_m, ext_m = split_internal_external(raw_score, rng)
            marks_rows.append({
                "student_id": sid,
                "student_name": s["student_name"],
                "department": dept,
                "section": s["section"],
                "semester": "Sem-3",
                "term_id": "2025-S3",
                "subject_code": code,
                "subject_name": sname,
                "credits": str(credits),
                "internal_marks": str(int_m),
                "external_marks": str(ext_m),
                "marks_obtained": str(raw_score),
                "max_marks": "100",
                "exam_date": PREV_DATES[code],
                "faculty_advisor": s["faculty_advisor"],
            })

        # ---- Current Term: 2026-S4 ----
        if sid in exact_curr_att:
            tc, ca, ml = exact_curr_att[sid]
        else:
            tc = 120
            ca = clamp_int(tc * np.clip(att_base, 64, 99) / 100.0, 74, 119)
            # Prevent accidental extra detentions below 75% except ~4 natural cases
            if ca < 90 and sid not in {"STU133", "STU145", "STU166", "STU199"}:
                ca = int(rng.integers(91, 116))
            ml = int(rng.choice([0, 0, 0, 1, 2, 3], p=[0.65, 0.08, 0.07, 0.10, 0.06, 0.04]))
            if sid in {"STU133", "STU145"}:
                ca = 86 if sid == "STU133" else 88
                ml = 4 if sid == "STU133" else 2
            elif sid == "STU166":
                ca = 85
                ml = 0
            elif sid == "STU199":
                ca = 89
                ml = 1

        att_rows.append({
            "student_id": sid,
            "term_id": "2026-S4",
            "academic_year": "2025-26",
            "semester": "Sem-4",
            "total_classes": str(tc),
            "classes_attended": str(ca),
            "medical_leave_approved": str(ml),
        })

        for j, (code, sname, credits, _, edate) in enumerate(SUBJECTS):
            if sid in exact_curr_marks:
                score = exact_curr_marks[sid][j]
            else:
                # Positive realistic correlation between attendance & marks
                # Keep non-showcase students <=85 per subject so Rank #1/#3/#5 ties stay exact
                att_boost = (ca / tc - 0.85) * 42.0
                score = clamp_int(ability + att_boost + subj_offset[code] + rng.normal(0, 6.2), 34, 85)
                # Ensure clean realistic pass/fail mix
                if score < 40 and sid not in {"STU135", "STU152", "STU171", "STU188", "STU209", "STU217"}:
                    score = int(rng.integers(42, 56))
                if sid == "STU135" and code == "CS403":
                    score = 33
                if sid == "STU152" and code == "CS403":
                    score = 35
                if sid == "STU171" and code == "CS404":
                    score = 36
                if sid == "STU188" and code == "CS405":
                    score = 32
                if sid == "STU209" and code == "CS403":
                    score = 37
                if sid == "STU217" and code == "CS401":
                    score = 35
            int_m, ext_m = split_internal_external(score, rng)
            marks_rows.append({
                "student_id": sid,
                "student_name": s["student_name"],
                "department": dept,
                "section": s["section"],
                "semester": "Sem-4",
                "term_id": "2026-S4",
                "subject_code": code,
                "subject_name": sname,
                "credits": str(credits),
                "internal_marks": str(int_m),
                "external_marks": str(ext_m),
                "marks_obtained": str(score),
                "max_marks": "100",
                "exam_date": edate,
                "faculty_advisor": s["faculty_advisor"],
            })

    marks_df = pd.DataFrame(marks_rows)
    att_df = pd.DataFrame(att_rows)

    # ==========================================================
    # INJECT DOCUMENTED, REAL-WORLD DIRTY DATA ANOMALIES
    # ==========================================================
    # A. Mixed absent tokens (6 rows in 2026-S4)
    absent_injections = [
        ("STU106", "CS402", "AB"),
        ("STU115", "CS403", "ABSENT"),
        ("STU128", "CS404", ""),
        ("STU149", "CS405", "-1"),
        ("STU168", "CS402", "NA"),
        ("STU191", "CS403", "N/A"),
    ]
    for sid, scode, tok in absent_injections:
        mask = (marks_df["student_id"] == sid) & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == scode)
        marks_df.loc[mask, "marks_obtained"] = tok
        marks_df.loc[mask, "external_marks"] = tok

    # B. Out-of-range marks (2 rows: >100 and <0)
    marks_df.loc[
        (marks_df["student_id"] == "STU131") & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == "CS403"),
        "marks_obtained",
    ] = "108"
    marks_df.loc[
        (marks_df["student_id"] == "STU144") & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == "CS403"),
        "marks_obtained",
    ] = "-12"

    # C. Corrupt non-numeric mark token ('ERR' -> quarantined / flagged invalid)
    marks_df.loc[
        (marks_df["student_id"] == "STU155") & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == "CS404"),
        "marks_obtained",
    ] = "ERR"

    # D. Percent-suffixed numeric string ('70%' -> sanitized to 70.0)
    marks_df.loc[
        (marks_df["student_id"] == "STU174") & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == "CS405"),
        "marks_obtained",
    ] = "70%"

    # E. Whitespace & lowercase casing anomalies (10 marks rows, 4 attendance rows)
    casing_targets = [
        ("STU105", "CS401", " stu105 ", " cs401 ", " cse "),
        ("STU107", "CS402", "stu107  ", "cs402", "CSE "),
        ("STU123", "CS403", " STU123", "CS403 ", " cse"),
        ("STU142", "CS404", " stu142", "cs404 ", "ece "),
        ("STU161", "CS405", "stu161 ", " CS405", "  ece"),
        ("STU183", "CS401", " STU183 ", " cs401", "it "),
        ("STU195", "CS402", "stu195", "cs402 ", " it "),
        ("STU210", "CS403", "  STU210", "cs403", "IT  "),
    ]
    for sid, scode, raw_sid, raw_sc, raw_dept in casing_targets:
        mask = (marks_df["student_id"] == sid) & (marks_df["term_id"] == "2026-S4") & (marks_df["subject_code"] == scode)
        marks_df.loc[mask, "student_id"] = raw_sid
        marks_df.loc[mask, "subject_code"] = raw_sc
        marks_df.loc[mask, "department"] = raw_dept
        if sid in {"STU105", "STU123", "STU183", "STU210"}:
            amask = (att_df["student_id"] == sid) & (att_df["term_id"] == "2026-S4")
            att_df.loc[amask, "student_id"] = raw_sid

    # F. Duplicate rows (5 duplicate marks rows, 3 duplicate attendance rows)
    dup_marks = marks_df.iloc[[0, 25, 110, 640, 815]].copy()
    marks_df = pd.concat([marks_df, dup_marks], ignore_index=True)

    dup_att = att_df.iloc[[1, 45, 130]].copy()
    att_df = pd.concat([att_df, dup_att], ignore_index=True)

    # G. Orphan marks rows (STU999 & STU998 not in attendance table -> quarantined)
    orphans = pd.DataFrame([
        {
            "student_id": "STU999", "student_name": "Ghost Record One",
            "department": "CSE", "section": "A", "semester": "Sem-4",
            "term_id": "2026-S4", "subject_code": "CS401",
            "subject_name": "Database Management Systems", "credits": "4",
            "internal_marks": "20", "external_marks": "50",
            "marks_obtained": "70", "max_marks": "100",
            "exam_date": "2026-05-12", "faculty_advisor": "Dr. Kavita Rao",
        },
        {
            "student_id": "STU998", "student_name": "Ghost Record Two",
            "department": "IT", "section": "B", "semester": "Sem-4",
            "term_id": "2026-S4", "subject_code": "CS403",
            "subject_name": "Operating Systems", "credits": "4",
            "internal_marks": "15", "external_marks": "42",
            "marks_obtained": "57", "max_marks": "100",
            "exam_date": "2026-05-16", "faculty_advisor": "Dr. Sunita Deshmukh",
        },
    ])
    marks_df = pd.concat([marks_df, orphans], ignore_index=True)

    # H. Save dimension seed for student master (clean canonical roster)
    dim_student_df = pd.DataFrame(students)
    dim_subject_df = pd.DataFrame([
        {"subject_code": c, "subject_name": n, "max_marks": 100, "credits": cr, "subject_lead": lead}
        for c, n, cr, lead, _ in SUBJECTS
    ])

    marks_path = os.path.join(out_dir, "raw_student_marks.csv")
    att_path = os.path.join(out_dir, "raw_student_attendance.csv")
    stu_path = os.path.join(out_dir, "raw_student_master.csv")
    sub_path = os.path.join(out_dir, "raw_subject_master.csv")

    marks_df.to_csv(marks_path, index=False)
    att_df.to_csv(att_path, index=False)
    dim_student_df.to_csv(stu_path, index=False)
    dim_subject_df.to_csv(sub_path, index=False)

    return {
        "raw_marks_rows": int(len(marks_df)),
        "raw_attendance_rows": int(len(att_df)),
        "students": int(len(dim_student_df)),
        "subjects": int(len(dim_subject_df)),
        "marks_path": marks_path,
        "att_path": att_path,
    }


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic dirty datasets for Student Performance ETL")
    parser.add_argument("--out-dir", default="data/raw", help="Output directory for raw CSV files")
    args = parser.parse_args()
    info = generate_datasets(args.out_dir)
    print(f"Generated raw datasets in {args.out_dir}:")
    for k, v in info.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
