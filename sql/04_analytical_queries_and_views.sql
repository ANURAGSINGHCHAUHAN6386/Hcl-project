-- =============================================================================
-- 04_analytical_queries_and_views.sql
-- Target RDBMS : Oracle Database 19c / 21c (Reporting Layer & BI Views)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- VIEW 1: VW_CLASS_RESULTS (Primary Power BI Star Fact View)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_CLASS_RESULTS AS
SELECT t.term_id, t.academic_year, t.semester, t.is_current_term,
       s.student_id, s.student_name, s.department, s.section, s.faculty_advisor,
       r.subjects_count, r.total_marks, r.max_total, r.overall_pct,
       r.attendance_pct, r.attendance_pct_with_ml, a.medical_leave_approved,
       a.classes_attended, a.total_classes, a.classes_short, a.attendance_flag,
       r.absent_subjects, r.failed_subjects, r.dq_warning_count,
       r.grade_code, r.grade_points, gs.description AS grade_description,
       r.result_status, r.result_status_with_ml, r.ml_recovered_flag,
       r.risk_score, r.risk_tier,
       r.overall_rank, r.overall_dense_rank, r.overall_row_num, r.dept_rank
FROM FACT_STUDENT_RESULTS r
JOIN DIM_STUDENT s      ON r.student_id = s.student_id
JOIN DIM_EXAM_TERM t    ON r.term_id    = t.term_id
JOIN FACT_ATTENDANCE a  ON r.student_id = a.student_id AND r.term_id = a.term_id
JOIN DIM_GRADE_SCALE gs ON r.grade_code = gs.grade_code;

-- -----------------------------------------------------------------------------
-- VIEW 2: VW_LOW_ATTENDANCE_ALERT (Actionable HOD Detention Intervention Queue)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_LOW_ATTENDANCE_ALERT AS
SELECT student_id, student_name, department, section, faculty_advisor,
       classes_attended, total_classes, attendance_pct, classes_short,
       medical_leave_approved, attendance_pct_with_ml,
       overall_pct, result_status, result_status_with_ml, ml_recovered_flag,
       risk_score
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y' AND attendance_pct < 75.0
ORDER BY attendance_pct ASC;

-- -----------------------------------------------------------------------------
-- VIEW 3: VW_DEPARTMENT_TOPPERS (Top 3 Merit Holders per Department)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_DEPARTMENT_TOPPERS AS
SELECT department, dept_rank, overall_rank, overall_dense_rank,
       student_id, student_name, section, total_marks, overall_pct,
       attendance_pct, grade_code
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y' AND result_status = 'PASS' AND dept_rank <= 3
ORDER BY department, dept_rank, attendance_pct DESC, student_id;

-- -----------------------------------------------------------------------------
-- VIEW 4: VW_SUBJECT_ANALYTICS (Subject Difficulty & Failure Bottlenecks)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_SUBJECT_ANALYTICS AS
SELECT m.term_id, sub.subject_code, sub.subject_name, sub.credits, sub.subject_lead,
       COUNT(*) AS enrolled_count,
       ROUND(AVG(m.marks_obtained), 2) AS avg_marks,
       ROUND(AVG(m.internal_marks), 2) AS avg_internal,
       ROUND(AVG(m.external_marks), 2) AS avg_external,
       SUM(CASE WHEN m.subject_status = 'PASS'   THEN 1 ELSE 0 END) AS pass_cnt,
       SUM(CASE WHEN m.subject_status = 'FAIL'   THEN 1 ELSE 0 END) AS fail_cnt,
       SUM(CASE WHEN m.subject_status = 'ABSENT' THEN 1 ELSE 0 END) AS absent_cnt,
       ROUND(SUM(CASE WHEN m.subject_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS pass_rate_pct
FROM FACT_SUBJECT_MARKS m
JOIN DIM_SUBJECT sub ON m.subject_code = sub.subject_code
GROUP BY m.term_id, sub.subject_code, sub.subject_name, sub.credits, sub.subject_lead;

-- -----------------------------------------------------------------------------
-- VIEW 5: VW_TERM_OVER_TERM_GROWTH (Sem-3 -> Sem-4 Longitudinal Progression)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_TERM_OVER_TERM_GROWTH AS
WITH lagged AS (
    SELECT student_id, student_name, department, section, term_id, semester,
           overall_pct, attendance_pct, result_status,
           LAG(overall_pct)    OVER (PARTITION BY student_id ORDER BY term_id) AS prev_pct,
           LAG(attendance_pct) OVER (PARTITION BY student_id ORDER BY term_id) AS prev_att
    FROM VW_CLASS_RESULTS
)
SELECT student_id, student_name, department, section,
       prev_pct AS sem3_pct, overall_pct AS sem4_pct,
       ROUND(overall_pct - prev_pct, 2) AS pct_growth,
       prev_att AS sem3_att, attendance_pct AS sem4_att,
       ROUND(attendance_pct - prev_att, 2) AS att_growth,
       result_status
FROM lagged
WHERE term_id = '2026-S4';

-- -----------------------------------------------------------------------------
-- EXECUTIVE ANALYTICAL QUERIES
-- -----------------------------------------------------------------------------

-- Q1: Tie-in-Rank Detector (Standard RANK vs DENSE_RANK vs Tie-Broken ROW_NUMBER)
SELECT overall_rank, overall_dense_rank, overall_row_num,
       student_id, student_name, department, total_marks, overall_pct, attendance_pct
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y'
  AND overall_rank IN (
      SELECT overall_rank FROM VW_CLASS_RESULTS
      WHERE is_current_term = 'Y' AND overall_rank IS NOT NULL
      GROUP BY overall_rank HAVING COUNT(*) > 1
  )
ORDER BY overall_rank, overall_row_num;

-- Q2: Department & Section Matrix with ROLLUP Grand Totals
SELECT COALESCE(department, 'ALL DEPTS') AS department,
       COALESCE(section, 'ALL')          AS section,
       COUNT(*) AS total_students,
       SUM(CASE WHEN result_status = 'PASS' THEN 1 ELSE 0 END) AS eligible_pass,
       ROUND(AVG(CASE WHEN result_status = 'PASS' THEN 100.0 ELSE 0 END), 2) AS eligible_pass_pct,
       ROUND(AVG(overall_pct), 2) AS avg_score_pct,
       ROUND(AVG(attendance_pct), 2) AS avg_att_pct,
       SUM(CASE WHEN attendance_pct < 75 THEN 1 ELSE 0 END) AS low_att_cnt
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y'
GROUP BY ROLLUP (department, section)
ORDER BY department NULLS LAST, section NULLS LAST;

-- Q3: Medical Leave Policy What-If Impact (Detained -> Recovered)
SELECT student_id, student_name, department, classes_attended, medical_leave_approved,
       attendance_pct AS raw_att_pct, attendance_pct_with_ml AS eff_att_pct,
       overall_pct, result_status AS current_status, result_status_with_ml AS what_if_status
FROM VW_LOW_ATTENDANCE_ALERT
WHERE ml_recovered_flag = 'Y'
ORDER BY classes_short ASC;

-- Q4: Quartile Segmentation (NTILE(4)) & Percentile Ranking
SELECT student_id, student_name, department, overall_pct, attendance_pct,
       NTILE(4) OVER (ORDER BY overall_pct DESC) AS performance_quartile,
       ROUND(PERCENT_RANK() OVER (ORDER BY overall_pct) * 100, 1) AS percentile_rank
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y'
ORDER BY overall_pct DESC;

-- Q5: High-Risk Early Warning Shortlist (Top 15 Students for Counseling)
SELECT student_id, student_name, department, section, faculty_advisor,
       overall_pct, attendance_pct, absent_subjects, failed_subjects,
       risk_score, risk_tier, result_status
FROM VW_CLASS_RESULTS
WHERE is_current_term = 'Y' AND risk_tier = 'HIGH'
ORDER BY risk_score DESC
FETCH FIRST 15 ROWS ONLY;
