-- =============================================================================
-- 03_pkg_student_grading.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Purpose      : Enterprise PL/SQL Package with Autonomous Transaction Audit
--                Logging, Deterministic Grade & Risk Engines, Set-Based Merge,
--                Tie-Aware Ranking, and Full Exception Handling.
-- =============================================================================

CREATE OR REPLACE PACKAGE PKG_STUDENT_GRADING AS
    FUNCTION FN_GET_LETTER_GRADE (
        p_overall_pct    IN NUMBER,
        p_absent_cnt     IN NUMBER,
        p_fail_cnt       IN NUMBER,
        p_attendance_pct IN NUMBER,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC;

    FUNCTION FN_GET_RESULT_STATUS (
        p_overall_pct    IN NUMBER,
        p_absent_cnt     IN NUMBER,
        p_fail_cnt       IN NUMBER,
        p_attendance_pct IN NUMBER,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC;

    FUNCTION FN_RISK_SCORE (
        p_att_pct      IN NUMBER,
        p_overall_pct  IN NUMBER,
        p_absent_cnt   IN NUMBER,
        p_fail_cnt     IN NUMBER,
        p_prev_pct     IN NUMBER DEFAULT NULL
    ) RETURN NUMBER DETERMINISTIC;

    PROCEDURE LOG_AUDIT (
        p_run_id         IN VARCHAR2,
        p_stage_name     IN VARCHAR2,
        p_term_id        IN VARCHAR2,
        p_source_rows    IN NUMBER,
        p_processed_rows IN NUMBER,
        p_rejected_rows  IN NUMBER,
        p_status         IN VARCHAR2,
        p_message        IN VARCHAR2
    );

    PROCEDURE PROC_CALCULATE_TERM_RESULTS (
        p_term_id        IN VARCHAR2,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    );
END PKG_STUDENT_GRADING;
/

CREATE OR REPLACE PACKAGE BODY PKG_STUDENT_GRADING AS

    FUNCTION FN_GET_LETTER_GRADE (
        p_overall_pct    IN NUMBER,
        p_absent_cnt     IN NUMBER,
        p_fail_cnt       IN NUMBER,
        p_attendance_pct IN NUMBER,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC IS
    BEGIN
        IF p_absent_cnt > 0 OR p_fail_cnt > 0 OR p_overall_pct < 40.0 THEN
            RETURN 'F';
        END IF;
        IF p_attendance_pct < p_att_threshold THEN
            RETURN 'F';
        END IF;
        IF p_overall_pct >= 90.0 THEN RETURN 'A+';
        ELSIF p_overall_pct >= 80.0 THEN RETURN 'A';
        ELSIF p_overall_pct >= 70.0 THEN RETURN 'B+';
        ELSIF p_overall_pct >= 60.0 THEN RETURN 'B';
        ELSIF p_overall_pct >= 50.0 THEN RETURN 'C';
        ELSE RETURN 'D';
        END IF;
    END FN_GET_LETTER_GRADE;

    FUNCTION FN_GET_RESULT_STATUS (
        p_overall_pct    IN NUMBER,
        p_absent_cnt     IN NUMBER,
        p_fail_cnt       IN NUMBER,
        p_attendance_pct IN NUMBER,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC IS
    BEGIN
        IF p_absent_cnt > 0 THEN RETURN 'FAIL (ABSENT)';
        ELSIF p_fail_cnt > 0 OR p_overall_pct < 40.0 THEN RETURN 'FAIL';
        ELSIF p_attendance_pct < p_att_threshold THEN RETURN 'DETAINED (LOW ATTENDANCE)';
        ELSE RETURN 'PASS';
        END IF;
    END FN_GET_RESULT_STATUS;

    FUNCTION FN_RISK_SCORE (
        p_att_pct      IN NUMBER,
        p_overall_pct  IN NUMBER,
        p_absent_cnt   IN NUMBER,
        p_fail_cnt     IN NUMBER,
        p_prev_pct     IN NUMBER DEFAULT NULL
    ) RETURN NUMBER DETERMINISTIC IS
        v_att_gap     NUMBER;
        v_acad_gap    NUMBER;
        v_fail_pen    NUMBER;
        v_decline_pen NUMBER := 0;
    BEGIN
        v_att_gap  := LEAST(100, GREATEST(0, (85 - p_att_pct) / 30 * 100));
        v_acad_gap := LEAST(100, GREATEST(0, (75 - p_overall_pct) / 45 * 100));
        v_fail_pen := LEAST(100, GREATEST(0, p_absent_cnt * 60 + p_fail_cnt * 45));
        IF p_prev_pct IS NOT NULL THEN
            v_decline_pen := LEAST(100, GREATEST(0, (p_prev_pct - p_overall_pct) * 6));
        END IF;
        RETURN ROUND(0.40 * v_att_gap + 0.35 * v_acad_gap + 0.15 * v_fail_pen + 0.10 * v_decline_pen, 2);
    END FN_RISK_SCORE;

    -- Autonomous transaction ensures audit logs survive even if caller rolls back
    PROCEDURE LOG_AUDIT (
        p_run_id         IN VARCHAR2,
        p_stage_name     IN VARCHAR2,
        p_term_id        IN VARCHAR2,
        p_source_rows    IN NUMBER,
        p_processed_rows IN NUMBER,
        p_rejected_rows  IN NUMBER,
        p_status         IN VARCHAR2,
        p_message        IN VARCHAR2
    ) IS
        PRAGMA AUTONOMOUS_TRANSACTION;
    BEGIN
        INSERT INTO ETL_AUDIT_LOG (
            run_id, stage_name, term_id, source_rows, processed_rows, rejected_rows, status, message
        ) VALUES (
            p_run_id, p_stage_name, p_term_id, p_source_rows, p_processed_rows, p_rejected_rows, p_status, SUBSTR(p_message, 1, 400)
        );
        COMMIT;
    END LOG_AUDIT;

    PROCEDURE PROC_CALCULATE_TERM_RESULTS (
        p_term_id        IN VARCHAR2,
        p_att_threshold  IN NUMBER DEFAULT 75.0
    ) IS
        v_run_id    VARCHAR2(40) := 'ORA-' || TO_CHAR(SYSTIMESTAMP, 'YYYYMMDD-HH24MISS');
        v_rows      NUMBER := 0;
        v_src_rows  NUMBER := 0;
        v_err_msg   VARCHAR2(400);
    BEGIN
        SELECT COUNT(*) INTO v_src_rows FROM FACT_SUBJECT_MARKS WHERE term_id = p_term_id;
        LOG_AUDIT(v_run_id, 'PROC_CALCULATE_TERM_RESULTS', p_term_id, v_src_rows, 0, 0, 'STARTED', 'Computing term results & ranks');

        DELETE FROM FACT_STUDENT_RESULTS WHERE term_id = p_term_id;

        -- Set-based INSERT combining grades, medical-leave what-if, risk score & tie-aware ranks
        INSERT INTO FACT_STUDENT_RESULTS (
            student_id, term_id, subjects_count, total_marks, max_total,
            overall_pct, attendance_pct, attendance_pct_with_ml,
            absent_subjects, failed_subjects, dq_warning_count,
            grade_code, grade_points, result_status, result_status_with_ml,
            ml_recovered_flag, risk_score, risk_tier,
            overall_rank, overall_dense_rank, overall_row_num, dept_rank
        )
        WITH base_agg AS (
            SELECT m.student_id,
                   m.term_id,
                   s.department,
                   COUNT(m.subject_code) AS subjects_count,
                   SUM(m.marks_obtained) AS total_marks,
                   SUM(sub.max_marks)    AS max_total,
                   ROUND(SUM(m.marks_obtained) / SUM(sub.max_marks) * 100, 2) AS overall_pct,
                   a.attendance_pct,
                   a.attendance_pct_with_ml,
                   SUM(CASE WHEN m.is_absent = 'Y' THEN 1 ELSE 0 END) AS absent_cnt,
                   SUM(CASE WHEN m.is_absent = 'N' AND m.marks_obtained < 40 THEN 1 ELSE 0 END) AS fail_cnt,
                   SUM(CASE WHEN m.dq_flag <> 'OK' THEN 1 ELSE 0 END) AS dq_warn_cnt
            FROM FACT_SUBJECT_MARKS m
            JOIN DIM_STUDENT s      ON m.student_id   = s.student_id
            JOIN DIM_SUBJECT sub    ON m.subject_code = sub.subject_code
            JOIN FACT_ATTENDANCE a  ON m.student_id   = a.student_id AND m.term_id = a.term_id
            WHERE m.term_id = p_term_id
            GROUP BY m.student_id, m.term_id, s.department, a.attendance_pct, a.attendance_pct_with_ml
        ),
        prev_term AS (
            SELECT student_id, overall_pct AS prev_overall_pct
            FROM FACT_STUDENT_RESULTS
            WHERE term_id <> p_term_id
        ),
        graded AS (
            SELECT b.*,
                   FN_GET_LETTER_GRADE(b.overall_pct, b.absent_cnt, b.fail_cnt, b.attendance_pct, p_att_threshold) AS grade_code,
                   FN_GET_RESULT_STATUS(b.overall_pct, b.absent_cnt, b.fail_cnt, b.attendance_pct, p_att_threshold) AS result_status,
                   FN_GET_RESULT_STATUS(b.overall_pct, b.absent_cnt, b.fail_cnt, b.attendance_pct_with_ml, p_att_threshold) AS result_status_ml,
                   FN_RISK_SCORE(b.attendance_pct, b.overall_pct, b.absent_cnt, b.fail_cnt, p.prev_overall_pct) AS risk_score
            FROM base_agg b
            LEFT JOIN prev_term p ON b.student_id = p.student_id
        )
        SELECT g.student_id,
               g.term_id,
               g.subjects_count,
               g.total_marks,
               g.max_total,
               g.overall_pct,
               g.attendance_pct,
               g.attendance_pct_with_ml,
               g.absent_cnt,
               g.fail_cnt,
               g.dq_warn_cnt,
               g.grade_code,
               gs.grade_points,
               g.result_status,
               g.result_status_ml,
               CASE WHEN g.result_status = 'DETAINED (LOW ATTENDANCE)' AND g.result_status_ml = 'PASS' THEN 'Y' ELSE 'N' END,
               g.risk_score,
               CASE
                   WHEN g.risk_score >= 55 OR g.attendance_pct < p_att_threshold OR g.absent_cnt > 0 OR g.fail_cnt > 0 THEN 'HIGH'
                   WHEN g.risk_score >= 30 OR g.attendance_pct < 80 THEN 'MEDIUM'
                   ELSE 'LOW'
               END,
               CASE WHEN g.result_status = 'PASS' THEN RANK()       OVER (PARTITION BY g.result_status ORDER BY g.total_marks DESC) END,
               CASE WHEN g.result_status = 'PASS' THEN DENSE_RANK() OVER (PARTITION BY g.result_status ORDER BY g.total_marks DESC) END,
               CASE WHEN g.result_status = 'PASS' THEN ROW_NUMBER() OVER (PARTITION BY g.result_status ORDER BY g.total_marks DESC, g.attendance_pct DESC, g.student_id ASC) END,
               CASE WHEN g.result_status = 'PASS' THEN RANK()       OVER (PARTITION BY g.result_status, g.department ORDER BY g.total_marks DESC) END
        FROM graded g
        JOIN DIM_GRADE_SCALE gs ON g.grade_code = gs.grade_code;

        v_rows := SQL%ROWCOUNT;
        COMMIT;
        LOG_AUDIT(v_run_id, 'PROC_CALCULATE_TERM_RESULTS', p_term_id, v_src_rows, v_rows, 0, 'SUCCESS',
                  'Processed ' || v_rows || ' student summaries cleanly.');
    EXCEPTION
        WHEN OTHERS THEN
            v_err_msg := SQLERRM;
            ROLLBACK;
            LOG_AUDIT(v_run_id, 'PROC_CALCULATE_TERM_RESULTS', p_term_id, v_src_rows, 0, 0, 'FAILED', v_err_msg);
            RAISE;
    END PROC_CALCULATE_TERM_RESULTS;

END PKG_STUDENT_GRADING;
/

-- Execute for both terms in chronological order so Term-over-Term delta populates
BEGIN
    PKG_STUDENT_GRADING.PROC_CALCULATE_TERM_RESULTS('2025-S3', 75.0);
    PKG_STUDENT_GRADING.PROC_CALCULATE_TERM_RESULTS('2026-S4', 75.0);
END;
/
