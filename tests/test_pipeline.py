"""
Automated Unit & Integration Test Suite for Student Performance ETL Pipeline
Covers token parsing, grading rules, attendance capping, medical-leave policy,
row reconciliation, orphan quarantine, tie-aware ranking, and SQL parity.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import unittest
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))

from clean_and_merge import compute_letter_grade, compute_risk_score, load_policy, parse_mark  # noqa: E402


class TestStudentPerformancePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = load_policy(os.path.join(ROOT, "config", "grading_policy.json"))
        cls.absent_tokens = {t.strip().upper() for t in cls.policy["absent_tokens"]}
        cls.proc_dir = os.path.join(ROOT, "data", "processed")
        with open(os.path.join(cls.proc_dir, "data_quality_report.json"), encoding="utf-8") as f:
            cls.dq = json.load(f)
        cls.summary = pd.read_csv(os.path.join(cls.proc_dir, "student_summary_results.csv"))
        cls.marks = pd.read_csv(os.path.join(cls.proc_dir, "clean_student_marks.csv"))
        cls.att = pd.read_csv(os.path.join(cls.proc_dir, "clean_student_attendance.csv"))
        cls.quar = pd.read_csv(os.path.join(cls.proc_dir, "quarantined_records.csv"))

    def test_01_absent_tokens_all_recognized(self):
        for tok in ["AB", "ABSENT", "ab", "  ", "", "-1", "NA", "N/A", "NONE", None]:
            val, is_ab, _, cat = parse_mark(tok, self.absent_tokens)
            self.assertEqual(val, 0.0)
            self.assertEqual(is_ab, "Y")
            self.assertEqual(cat, "ABSENT")

    def test_02_out_of_range_marks_clamped(self):
        self.assertEqual(parse_mark("108", self.absent_tokens)[0], 100.0)
        self.assertEqual(parse_mark("108", self.absent_tokens)[3], "CLAMPED")
        self.assertEqual(parse_mark("-12", self.absent_tokens)[0], 0.0)
        self.assertEqual(parse_mark("-12", self.absent_tokens)[3], "CLAMPED")

    def test_03_percent_suffix_sanitized(self):
        val, is_ab, _, cat = parse_mark("70%", self.absent_tokens)
        self.assertEqual((val, is_ab, cat), (70.0, "N", "SANITIZED"))

    def test_04_corrupt_non_numeric_safe(self):
        val, is_ab, flag, cat = parse_mark("ERR", self.absent_tokens)
        self.assertEqual((val, is_ab, cat), (0.0, "N", "INVALID_TOKEN"))
        self.assertIn("corrupt_non_numeric", flag)

    def test_05_grade_boundaries(self):
        self.assertEqual(compute_letter_grade(90.0, False, False, 90.0, self.policy), ("A+", 10, "PASS"))
        self.assertEqual(compute_letter_grade(80.0, False, False, 75.0, self.policy), ("A", 9, "PASS"))
        self.assertEqual(compute_letter_grade(70.0, False, False, 80.0, self.policy), ("B+", 8, "PASS"))
        self.assertEqual(compute_letter_grade(40.0, False, False, 75.0, self.policy), ("D", 5, "PASS"))

    def test_06_single_subject_fail_overrides_high_avg(self):
        self.assertEqual(compute_letter_grade(78.0, False, True, 95.0, self.policy), ("F", 0, "FAIL"))

    def test_07_absent_overrides_high_avg(self):
        self.assertEqual(compute_letter_grade(85.0, True, False, 95.0, self.policy), ("F", 0, "FAIL (ABSENT)"))

    def test_08_low_attendance_detains_passing_student(self):
        self.assertEqual(compute_letter_grade(85.0, False, False, 74.99, self.policy), ("F", 0, "DETAINED (LOW ATTENDANCE)"))

    def test_09_row_lineage_reconciliation(self):
        self.assertEqual(self.dq["reconciliation_status"], "PASS")
        self.assertEqual(
            self.dq["raw_marks_rows"] - self.dq["marks_duplicates_removed"] - self.dq["orphan_mark_rows_quarantined"],
            self.dq["clean_marks_rows"],
        )
        self.assertEqual(
            self.dq["raw_attendance_rows"] - self.dq["attendance_duplicates_removed"],
            self.dq["clean_attendance_rows"],
        )

    def test_10_exact_student_and_subject_cardinality(self):
        self.assertEqual(len(self.summary), 120)
        self.assertTrue(self.summary["student_id"].is_unique)
        self.assertTrue((self.summary["subjects_count"] == 5).all())

    def test_11_no_duplicates_remain(self):
        self.assertEqual(self.marks.duplicated(["student_id", "subject_code", "term_id"]).sum(), 0)
        self.assertEqual(self.att.duplicated(["student_id", "term_id"]).sum(), 0)

    def test_12_no_whitespace_or_lowercase_keys(self):
        self.assertTrue((self.marks["student_id"] == self.marks["student_id"].str.strip().str.upper()).all())
        self.assertTrue((self.marks["subject_code"] == self.marks["subject_code"].str.strip().str.upper()).all())

    def test_13_attendance_capped_at_100(self):
        self.assertTrue((self.att["attendance_pct"] <= 100.0).all())
        stu120 = self.att[(self.att["student_id"] == "STU120") & (self.att["term_id"] == "2026-S4")].iloc[0]
        self.assertEqual(stu120["classes_attended"], 120)
        self.assertEqual(stu120["attendance_pct"], 100.0)

    def test_14_orphans_quarantined(self):
        orphan_ids = set(self.quar["student_id"].unique())
        self.assertIn("STU999", orphan_ids)
        self.assertIn("STU998", orphan_ids)
        self.assertNotIn("STU999", set(self.summary["student_id"]))

    def test_15_tie_ranks_competition_vs_dense(self):
        top2 = self.summary[self.summary["total_marks"] == 465.0]
        self.assertEqual(len(top2), 2)
        self.assertTrue((top2["overall_rank"] == 1).all())
        rank3 = self.summary[self.summary["total_marks"] == 445.0]
        self.assertEqual(len(rank3), 2)
        self.assertTrue((rank3["overall_rank"] == 3).all())
        self.assertTrue((rank3["overall_dense_rank"] == 2).all())

    def test_16_medical_leave_recovery_flag(self):
        rec = self.summary[self.summary["ml_recovered_flag"] == "Y"]
        self.assertGreaterEqual(len(rec), 4)
        self.assertTrue((rec["result_status"] == "DETAINED (LOW ATTENDANCE)").all())
        self.assertTrue((rec["result_status_with_ml"] == "PASS").all())

    def test_17_risk_score_bounds_and_tiers(self):
        rs, tier = compute_risk_score(60.0, 45.0, 1, 1, 60.0, self.policy)
        self.assertTrue(0.0 <= rs <= 100.0)
        self.assertEqual(tier, "HIGH")
        self.assertTrue(((self.summary["risk_score"] >= 0) & (self.summary["risk_score"] <= 100)).all())

    def test_18_sqlite_warehouse_fk_and_row_count(self):
        db_path = os.path.join(ROOT, "data", "warehouse.db")
        self.assertTrue(os.path.exists(db_path))
        conn = sqlite3.connect(db_path)
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM FACT_SUBJECT_MARKS").fetchone()[0], 1200)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM FACT_STUDENT_RESULTS WHERE term_id='2026-S4'").fetchone()[0], 120)
        conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
