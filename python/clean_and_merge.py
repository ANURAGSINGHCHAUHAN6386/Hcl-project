"""
Student Performance & Attendance ETL Pipeline (v2.0)
Production-grade CLI pipeline using configurable grading policy, structured
logging, exception-safe token parsing, full row-lineage reconciliation,
tie-aware merit ranking, what-if medical-leave simulation, and composite
early-warning risk scoring.

Usage:
    python python/clean_and_merge.py \
        --data-dir data/raw \
        --out-dir data/processed \
        --config config/grading_policy.json
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd


def setup_logger(log_dir: str) -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger("student_etl")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(os.path.join(log_dir, "etl_run.log"), mode="w", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def load_policy(config_path: str) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_mark(val: Any, absent_tokens: set[str]) -> tuple[float, str, str | None, str]:
    """
    Exception-safe mark parser.
    Returns: (effective_mark, is_absent, dq_issue, resolution_category)
      resolution_category in {'VALID', 'ABSENT', 'CLAMPED', 'SANITIZED', 'INVALID_TOKEN'}
    """
    if pd.isna(val):
        return 0.0, "Y", "absent_null", "ABSENT"

    raw_str = str(val).strip()
    upper = raw_str.upper()
    if upper in absent_tokens:
        return 0.0, "Y", f"absent_token({upper or 'EMPTY'})", "ABSENT"

    # Strip trailing percent sign if numeric (e.g. '70%' -> '70')
    sanitized = False
    if re.fullmatch(r"-?\d+(\.\d+)?%", raw_str):
        raw_str = raw_str[:-1]
        sanitized = True

    try:
        num = float(raw_str)
    except ValueError:
        return 0.0, "N", f"corrupt_non_numeric({upper})", "INVALID_TOKEN"

    if num > 100.0:
        return 100.0, "N", f"out_of_range_high({num:g}->100)", "CLAMPED"
    if num < 0.0:
        return 0.0, "N", f"out_of_range_neg({num:g}->0)", "CLAMPED"
    if sanitized:
        return num, "N", f"stripped_percent_sign({upper}->{num:g})", "SANITIZED"
    return num, "N", None, "VALID"


def compute_letter_grade(
    overall_pct: float,
    any_absent: bool,
    any_subject_fail: bool,
    att_pct: float,
    policy: dict[str, Any],
) -> tuple[str, int, str]:
    """Deterministic institutional grading matching Oracle PKG_STUDENT_GRADING."""
    att_threshold = float(policy["attendance_threshold_pct"])
    overall_pass = float(policy["overall_pass_pct"])

    if any_absent:
        return "F", 0, "FAIL (ABSENT)"
    if any_subject_fail or overall_pct < overall_pass:
        return "F", 0, "FAIL"
    if att_pct < att_threshold:
        return "F", 0, "DETAINED (LOW ATTENDANCE)"

    for tier in policy["grade_scale"]:
        if tier["grade_code"] != "F" and overall_pct >= float(tier["min_pct"]):
            return tier["grade_code"], int(tier["grade_points"]), "PASS"
    return "D", 5, "PASS"


def compute_risk_score(
    att_pct: float,
    overall_pct: float,
    absent_cnt: int,
    failed_cnt: int,
    prev_pct: float | float,
    policy: dict[str, Any],
) -> tuple[float, str]:
    """Composite early-warning risk index in [0, 100] (higher = more at risk)."""
    w = policy["risk_score_weights"]
    att_gap = float(np.clip((85.0 - att_pct) / 30.0 * 100.0, 0.0, 100.0))
    acad_gap = float(np.clip((75.0 - overall_pct) / 45.0 * 100.0, 0.0, 100.0))
    fail_pen = float(np.clip((absent_cnt * 60.0 + failed_cnt * 45.0), 0.0, 100.0))
    if pd.isna(prev_pct):
        decline_pen = 0.0
    else:
        delta = overall_pct - float(prev_pct)
        decline_pen = float(np.clip(-delta * 6.0, 0.0, 100.0))

    score = round(
        w["attendance_gap"] * att_gap
        + w["academic_gap"] * acad_gap
        + w["subject_failures_or_absents"] * fail_pen
        + w["term_over_term_decline"] * decline_pen,
        2,
    )
    if score >= 55.0 or att_pct < 75.0 or absent_cnt > 0 or failed_cnt > 0:
        tier = "HIGH"
    elif score >= 30.0 or att_pct < 80.0:
        tier = "MEDIUM"
    else:
        tier = "LOW"
    return score, tier


def run_pipeline(
    data_dir: str,
    out_dir: str,
    config_path: str,
    log_dir: str | None = None,
) -> dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    logger = setup_logger(log_dir or os.path.join(os.path.dirname(out_dir), "logs"))
    policy = load_policy(config_path)
    absent_tokens = {t.strip().upper() for t in policy["absent_tokens"]}
    att_threshold = float(policy["attendance_threshold_pct"])
    subj_pass_marks = float(policy["subject_pass_marks"])
    curr_term = policy["current_term_id"]
    prev_term = policy["previous_term_id"]
    run_id = datetime.now(timezone.utc).strftime("RUN-%Y%m%d-%H%M%S")

    logger.info("Starting ETL run %s | policy v%s", run_id, policy["version"])
    anomaly_log: list[dict[str, Any]] = []

    # 1. Load raw CSV datasets as strings to prevent silent coercion
    raw_marks = pd.read_csv(os.path.join(data_dir, "raw_student_marks.csv"), dtype=str, keep_default_na=False)
    raw_att = pd.read_csv(os.path.join(data_dir, "raw_student_attendance.csv"), dtype=str, keep_default_na=False)
    raw_students = pd.read_csv(os.path.join(data_dir, "raw_student_master.csv"), dtype=str, keep_default_na=False)
    raw_subjects = pd.read_csv(os.path.join(data_dir, "raw_subject_master.csv"), dtype=str, keep_default_na=False)

    raw_marks_count = len(raw_marks)
    raw_att_count = len(raw_att)
    logger.info("Loaded raw_marks=%d rows, raw_attendance=%d rows", raw_marks_count, raw_att_count)

    # 2. Standardize identifiers & detect whitespace/casing anomalies
    casing_fixed_marks = 0
    for col in ["student_id", "subject_code", "department", "section", "term_id"]:
        cleaned = raw_marks[col].astype(str).str.strip().str.upper()
        diff = cleaned != raw_marks[col]
        if col == "student_id":
            for _, r in raw_marks[diff].iterrows():
                anomaly_log.append({
                    "dataset": "raw_student_marks", "record_key": f"{r['student_id'].strip().upper()}|{r['subject_code'].strip().upper()}|{r['term_id'].strip().upper()}",
                    "check_name": "Whitespace/Casing", "raw_value": repr(r[col]),
                    "clean_value": cleaned.loc[r.name], "action": "TRIM_UPPER", "severity": "LOW",
                })
        casing_fixed_marks += int(diff.sum())
        raw_marks[col] = cleaned
    for col in ["student_name", "subject_name", "semester", "faculty_advisor", "exam_date"]:
        raw_marks[col] = raw_marks[col].astype(str).str.strip()

    casing_fixed_att = 0
    for col in ["student_id", "term_id"]:
        cleaned = raw_att[col].astype(str).str.strip().str.upper()
        diff = cleaned != raw_att[col]
        casing_fixed_att += int(diff.sum())
        raw_att[col] = cleaned
    for col in ["academic_year", "semester"]:
        raw_att[col] = raw_att[col].astype(str).str.strip()

    # 3. Deduplicate on natural composite keys (student_id, subject_code, term_id) & (student_id, term_id)
    dup_marks_mask = raw_marks.duplicated(subset=["student_id", "subject_code", "term_id"], keep="first")
    for _, r in raw_marks[dup_marks_mask].iterrows():
        anomaly_log.append({
            "dataset": "raw_student_marks", "record_key": f"{r['student_id']}|{r['subject_code']}|{r['term_id']}",
            "check_name": "Duplicate Row", "raw_value": f"marks={r['marks_obtained']}",
            "clean_value": "REMOVED", "action": "DEDUP_KEEP_FIRST", "severity": "MEDIUM",
        })
    clean_marks = raw_marks[~dup_marks_mask].copy()
    marks_dups_removed = int(dup_marks_mask.sum())

    dup_att_mask = raw_att.duplicated(subset=["student_id", "term_id"], keep="first")
    for _, r in raw_att[dup_att_mask].iterrows():
        anomaly_log.append({
            "dataset": "raw_student_attendance", "record_key": f"{r['student_id']}|{r['term_id']}",
            "check_name": "Duplicate Row", "raw_value": f"attended={r['classes_attended']}/{r['total_classes']}",
            "clean_value": "REMOVED", "action": "DEDUP_KEEP_FIRST", "severity": "MEDIUM",
        })
    clean_att = raw_att[~dup_att_mask].copy()
    att_dups_removed = int(dup_att_mask.sum())

    # 4. Quarantine orphan marks rows with no matching attendance (student_id, term_id)
    valid_att_keys = set(zip(clean_att["student_id"], clean_att["term_id"]))
    orphan_mask = ~pd.Series(
        [(sid, tid) in valid_att_keys for sid, tid in zip(clean_marks["student_id"], clean_marks["term_id"])],
        index=clean_marks.index,
    )
    orphan_df = clean_marks[orphan_mask].copy()
    orphan_df["quarantine_reason"] = "ORPHAN_NO_ATTENDANCE_RECORD"
    for _, r in orphan_df.iterrows():
        anomaly_log.append({
            "dataset": "raw_student_marks", "record_key": f"{r['student_id']}|{r['subject_code']}|{r['term_id']}",
            "check_name": "Orphan Student", "raw_value": f"marks={r['marks_obtained']}",
            "clean_value": "QUARANTINED", "action": "MOVE_TO_DEAD_LETTER", "severity": "HIGH",
        })
    clean_marks = clean_marks[~orphan_mask].copy()

    # 5. Parse & validate marks tokens (absent, clamped, sanitized, corrupt)
    parsed = clean_marks["marks_obtained"].apply(lambda v: parse_mark(v, absent_tokens))
    clean_marks["effective_marks"] = [p[0] for p in parsed]
    clean_marks["is_absent"] = [p[1] for p in parsed]
    clean_marks["dq_flag"] = [p[2] if p[2] else "OK" for p in parsed]
    clean_marks["resolution_category"] = [p[3] for p in parsed]
    clean_marks["max_marks"] = clean_marks["max_marks"].astype(float)
    clean_marks["credits"] = clean_marks["credits"].astype(int)

    # Log non-OK marks anomalies
    for _, r in clean_marks[clean_marks["resolution_category"] != "VALID"].iterrows():
        sev = "HIGH" if r["resolution_category"] in {"INVALID_TOKEN", "CLAMPED"} else "MEDIUM"
        anomaly_log.append({
            "dataset": "raw_student_marks", "record_key": f"{r['student_id']}|{r['subject_code']}|{r['term_id']}",
            "check_name": r["resolution_category"], "raw_value": repr(r["marks_obtained"]),
            "clean_value": f"{r['effective_marks']:g} (absent={r['is_absent']})",
            "action": r["dq_flag"], "severity": sev,
        })

    # Track corrupt non-numeric tokens in quarantine table (also retained in clean as 0/flagged for manual audit)
    corrupt_df = clean_marks[clean_marks["resolution_category"] == "INVALID_TOKEN"].copy()
    corrupt_df["quarantine_reason"] = corrupt_df["dq_flag"]
    quarantine_all = pd.concat([orphan_df, corrupt_df], ignore_index=True)

    # Derive clean internal/external marks safely
    clean_marks["internal_marks_clean"] = np.where(
        clean_marks["is_absent"] == "Y", 0.0,
        pd.to_numeric(clean_marks["internal_marks"], errors="coerce").fillna(0.0).clip(0, 30),
    )
    clean_marks["external_marks_clean"] = np.where(
        clean_marks["is_absent"] == "Y", 0.0,
        np.clip(clean_marks["effective_marks"] - clean_marks["internal_marks_clean"], 0, 70),
    )
    clean_marks["subject_status"] = np.where(
        clean_marks["is_absent"] == "Y", "ABSENT",
        np.where(clean_marks["effective_marks"] >= subj_pass_marks, "PASS", "FAIL"),
    )

    # 6. Validate attendance bounds & compute raw + medical-leave-adjusted attendance
    clean_att["total_classes"] = clean_att["total_classes"].astype(int)
    clean_att["classes_attended_raw"] = clean_att["classes_attended"].astype(int)
    clean_att["medical_leave_approved"] = clean_att["medical_leave_approved"].astype(int)

    over_cap = clean_att["classes_attended_raw"] > clean_att["total_classes"]
    for _, r in clean_att[over_cap].iterrows():
        anomaly_log.append({
            "dataset": "raw_student_attendance", "record_key": f"{r['student_id']}|{r['term_id']}",
            "check_name": "Attendance > 100%", "raw_value": f"{r['classes_attended_raw']}/{r['total_classes']}",
            "clean_value": f"{r['total_classes']}/{r['total_classes']} (100.0%)",
            "action": "CAP_TO_TOTAL_CLASSES", "severity": "HIGH",
        })
    clean_att["classes_attended"] = np.minimum(clean_att["classes_attended_raw"], clean_att["total_classes"])
    clean_att["attendance_pct"] = np.round(clean_att["classes_attended"] / clean_att["total_classes"] * 100.0, 2)
    clean_att["classes_attended_with_ml"] = np.minimum(
        clean_att["classes_attended"] + clean_att["medical_leave_approved"], clean_att["total_classes"]
    )
    clean_att["attendance_pct_with_ml"] = np.round(
        clean_att["classes_attended_with_ml"] / clean_att["total_classes"] * 100.0, 2
    )
    clean_att["attendance_flag"] = np.where(clean_att["attendance_pct"] < att_threshold, "LOW_ATTENDANCE", "OK")
    clean_att["classes_short"] = np.maximum(
        0, np.ceil(att_threshold / 100.0 * clean_att["total_classes"]).astype(int) - clean_att["classes_attended"]
    )

    # 7. Merge clean marks & attendance (guaranteed 100% referential integrity)
    # Use canonical attributes from DIM_STUDENT so fact rows can never split a student
    dim_stu_lookup = raw_students[["student_id", "student_name", "department", "section", "faculty_advisor"]].copy()
    dim_stu_lookup["student_id"] = dim_stu_lookup["student_id"].str.strip().str.upper()
    clean_marks = clean_marks.drop(columns=["student_name", "department", "section", "faculty_advisor"]).merge(
        dim_stu_lookup, on="student_id", how="inner"
    )
    merged_detail = clean_marks.merge(
        clean_att[[
            "student_id", "term_id", "academic_year", "total_classes", "classes_attended",
            "medical_leave_approved", "attendance_pct", "attendance_pct_with_ml",
            "attendance_flag", "classes_short",
        ]],
        on=["student_id", "term_id"],
        how="inner",
    )

    # 8. Aggregate student-term summary
    student_agg = merged_detail.groupby(
        [
            "student_id", "student_name", "department", "section", "term_id", "semester",
            "academic_year", "faculty_advisor", "total_classes", "classes_attended",
            "medical_leave_approved", "attendance_pct", "attendance_pct_with_ml",
            "attendance_flag", "classes_short",
        ],
        as_index=False,
    ).agg(
        subjects_count=("subject_code", "count"),
        total_marks=("effective_marks", "sum"),
        max_total=("max_marks", "sum"),
        absent_subjects=("is_absent", lambda s: int((s == "Y").sum())),
        failed_subjects=("subject_status", lambda s: int((s == "FAIL").sum())),
        dq_warning_count=("resolution_category", lambda s: int((s != "VALID").sum())),
    )
    student_agg["overall_pct"] = np.round(student_agg["total_marks"] / student_agg["max_total"] * 100.0, 2)

    # Merge previous term percentage for Term-over-Term delta
    prev_scores = student_agg[student_agg["term_id"] == prev_term][["student_id", "overall_pct", "attendance_pct"]].rename(
        columns={"overall_pct": "prev_overall_pct", "attendance_pct": "prev_attendance_pct"}
    )
    student_agg = student_agg.merge(prev_scores, on="student_id", how="left")
    student_agg["pct_delta_vs_prev"] = np.where(
        student_agg["term_id"] == curr_term,
        np.round(student_agg["overall_pct"] - student_agg["prev_overall_pct"], 2),
        np.nan,
    )
    student_agg["att_delta_vs_prev"] = np.where(
        student_agg["term_id"] == curr_term,
        np.round(student_agg["attendance_pct"] - student_agg["prev_attendance_pct"], 2),
        np.nan,
    )

    # Apply deterministic grading & what-if medical leave policy
    grades, gpoints, statuses, ml_statuses, risk_scores, risk_tiers = [], [], [], [], [], []
    for _, row in student_agg.iterrows():
        g, gp, st = compute_letter_grade(
            row["overall_pct"], row["absent_subjects"] > 0, row["failed_subjects"] > 0,
            row["attendance_pct"], policy,
        )
        _, _, ml_st = compute_letter_grade(
            row["overall_pct"], row["absent_subjects"] > 0, row["failed_subjects"] > 0,
            row["attendance_pct_with_ml"], policy,
        )
        rs, rt = compute_risk_score(
            row["attendance_pct"], row["overall_pct"],
            int(row["absent_subjects"]), int(row["failed_subjects"]),
            row["prev_overall_pct"] if row["term_id"] == curr_term else np.nan, policy,
        )
        grades.append(g)
        gpoints.append(gp)
        statuses.append(st)
        ml_statuses.append(ml_st)
        risk_scores.append(rs)
        risk_tiers.append(rt)

    student_agg["grade"] = grades
    student_agg["grade_points"] = gpoints
    student_agg["result_status"] = statuses
    student_agg["result_status_with_ml"] = ml_statuses
    student_agg["ml_recovered_flag"] = np.where(
        (student_agg["result_status"] == "DETAINED (LOW ATTENDANCE)")
        & (student_agg["result_status_with_ml"] == "PASS"),
        "Y", "N",
    )
    student_agg["risk_score"] = risk_scores
    student_agg["risk_tier"] = risk_tiers

    # 9. Tie-aware rankings per term (PASS students only)
    for col in ["overall_rank", "overall_dense_rank", "overall_row_num", "dept_rank"]:
        student_agg[col] = pd.Series([pd.NA] * len(student_agg), dtype="Int64")

    for tid in [prev_term, curr_term]:
        pmask = (student_agg["term_id"] == tid) & (student_agg["result_status"] == "PASS")
        if pmask.any():
            student_agg.loc[pmask, "overall_rank"] = (
                student_agg.loc[pmask, "total_marks"].rank(method="min", ascending=False).astype(int)
            )
            student_agg.loc[pmask, "overall_dense_rank"] = (
                student_agg.loc[pmask, "total_marks"].rank(method="dense", ascending=False).astype(int)
            )
            # Deterministic row number tie-breaker: total_marks DESC, attendance_pct DESC, student_id ASC
            ordered = student_agg.loc[pmask].sort_values(
                by=["total_marks", "attendance_pct", "student_id"],
                ascending=[False, False, True],
            )
            student_agg.loc[ordered.index, "overall_row_num"] = np.arange(1, len(ordered) + 1)
            student_agg.loc[pmask, "dept_rank"] = (
                student_agg.loc[pmask].groupby("department")["total_marks"]
                .rank(method="min", ascending=False).astype(int)
            )

    # Sort cleanly (current term first, rank asc with ties broken by attendance desc)
    student_agg = student_agg.sort_values(
        by=["term_id", "overall_rank", "attendance_pct", "student_id"],
        ascending=[False, True, False, True],
        na_position="last",
    ).reset_index(drop=True)

    # 10. Current-term convenience extracts
    curr_summary = student_agg[student_agg["term_id"] == curr_term].copy().reset_index(drop=True)
    low_att_df = curr_summary[curr_summary["attendance_pct"] < att_threshold].sort_values("attendance_pct")
    anomaly_df = pd.DataFrame(anomaly_log)

    # 11. Strict Row-Lineage Reconciliation Assert
    expected_clean_marks = raw_marks_count - marks_dups_removed - len(orphan_df)
    assert len(clean_marks) == expected_clean_marks, (
        f"Marks reconciliation failed: {len(clean_marks)} != {expected_clean_marks}"
    )
    expected_clean_att = raw_att_count - att_dups_removed
    assert len(clean_att) == expected_clean_att, (
        f"Attendance reconciliation failed: {len(clean_att)} != {expected_clean_att}"
    )
    assert len(merged_detail) == len(clean_marks), "Merge dropped valid rows!"
    assert len(curr_summary) == len(raw_students), (
        f"Current term student count mismatch: {len(curr_summary)} != {len(raw_students)}"
    )
    assert (curr_summary["subjects_count"] == len(raw_subjects)).all(), (
        "Not every student has all 5 subjects!"
    )

    # 12. Build rich DQ report JSON
    dq_report = {
        "run_id": run_id,
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy_version": policy["version"],
        "current_term_id": curr_term,
        "previous_term_id": prev_term,
        "reconciliation_status": "PASS",
        "raw_marks_rows": int(raw_marks_count),
        "marks_duplicates_removed": int(marks_dups_removed),
        "orphan_mark_rows_quarantined": int(len(orphan_df)),
        "clean_marks_rows": int(len(clean_marks)),
        "raw_attendance_rows": int(raw_att_count),
        "attendance_duplicates_removed": int(att_dups_removed),
        "clean_attendance_rows": int(len(clean_att)),
        "casing_cells_normalized_marks": int(casing_fixed_marks),
        "casing_cells_normalized_att": int(casing_fixed_att),
        "absent_entries_normalized": int((clean_marks["resolution_category"] == "ABSENT").sum()),
        "out_of_range_clamped": int((clean_marks["resolution_category"] == "CLAMPED").sum()),
        "percent_strings_sanitized": int((clean_marks["resolution_category"] == "SANITIZED").sum()),
        "corrupt_non_numeric_flagged": int((clean_marks["resolution_category"] == "INVALID_TOKEN").sum()),
        "attendance_over_100_capped": int(over_cap.sum()),
        "total_anomalies_logged": int(len(anomaly_df)),
        "current_term_students": int(len(curr_summary)),
        "pass_students": int((curr_summary["result_status"] == "PASS").sum()),
        "detained_students": int((curr_summary["result_status"] == "DETAINED (LOW ATTENDANCE)").sum()),
        "fail_academic_students": int((curr_summary["result_status"] == "FAIL").sum()),
        "fail_absent_students": int((curr_summary["result_status"] == "FAIL (ABSENT)").sum()),
        "low_attendance_students": int(len(low_att_df)),
        "medical_leave_recoverable_students": int((curr_summary["ml_recovered_flag"] == "Y").sum()),
        "eligible_pass_rate_pct": round(float((curr_summary["result_status"] == "PASS").mean() * 100.0), 2),
        "academic_pass_rate_pct": round(
            float(((curr_summary["absent_subjects"] == 0) & (curr_summary["failed_subjects"] == 0) & (curr_summary["overall_pct"] >= 40.0)).mean() * 100.0),
            2,
        ),
        "avg_overall_pct": round(float(curr_summary["overall_pct"].mean()), 2),
        "avg_attendance_pct": round(float(curr_summary["attendance_pct"].mean()), 2),
    }

    # 13. Export processed CSVs & JSON audit report
    raw_students.to_csv(os.path.join(out_dir, "dim_student.csv"), index=False)
    raw_subjects.to_csv(os.path.join(out_dir, "dim_subject.csv"), index=False)
    clean_marks.to_csv(os.path.join(out_dir, "clean_student_marks.csv"), index=False)
    clean_att.to_csv(os.path.join(out_dir, "clean_student_attendance.csv"), index=False)
    merged_detail.to_csv(os.path.join(out_dir, "merged_subject_performance.csv"), index=False)
    student_agg.to_csv(os.path.join(out_dir, "student_results_all_terms.csv"), index=False)
    curr_summary.to_csv(os.path.join(out_dir, "student_summary_results.csv"), index=False)
    low_att_df.to_csv(os.path.join(out_dir, "low_attendance_list.csv"), index=False)
    quarantine_all.to_csv(os.path.join(out_dir, "quarantined_records.csv"), index=False)
    anomaly_df.to_csv(os.path.join(out_dir, "data_quality_anomaly_log.csv"), index=False)
    with open(os.path.join(out_dir, "data_quality_report.json"), "w", encoding="utf-8") as f:
        json.dump(dq_report, f, indent=2)

    logger.info(
        "Reconciliation PASS | marks: %d -> %d | att: %d -> %d | anomalies=%d",
        raw_marks_count, len(clean_marks), raw_att_count, len(clean_att), len(anomaly_df),
    )
    logger.info(
        "Current term (%s): N=%d | PASS=%d (%.1f%%) | DETAINED=%d (ML recoverable=%d) | FAIL=%d | ABSENT=%d",
        curr_term, dq_report["current_term_students"], dq_report["pass_students"],
        dq_report["eligible_pass_rate_pct"], dq_report["detained_students"],
        dq_report["medical_leave_recoverable_students"], dq_report["fail_academic_students"],
        dq_report["fail_absent_students"],
    )
    return dq_report


def main():
    parser = argparse.ArgumentParser(description="Student Performance & Attendance ETL Pipeline v2.0")
    parser.add_argument("--data-dir", default="data/raw", help="Input directory containing raw CSVs")
    parser.add_argument("--out-dir", default="data/processed", help="Output directory for cleaned CSVs")
    parser.add_argument("--config", default="config/grading_policy.json", help="Path to grading policy JSON")
    parser.add_argument("--log-dir", default="logs", help="Directory for execution logs")
    args = parser.parse_args()

    dq = run_pipeline(args.data_dir, args.out_dir, args.config, args.log_dir)
    print("\n=== DATA QUALITY AUDIT SUMMARY ===")
    print(json.dumps(dq, indent=2))


if __name__ == "__main__":
    main()
