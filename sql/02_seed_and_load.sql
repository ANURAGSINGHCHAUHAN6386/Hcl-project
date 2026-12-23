-- =============================================================================
-- 02_seed_and_load.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Purpose      : Truly IDEMPOTENT MERGE-based dimension seeds, External Table
--                definitions, and safe UPSERT loaders for all Fact tables.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. IDEMPOTENT SEED: DIM_GRADE_SCALE (Safe to run repeatedly)
-- -----------------------------------------------------------------------------
MERGE INTO DIM_GRADE_SCALE tgt
USING (
    SELECT 'A+' AS grade_code, 90.00 AS min_pct, 100.00 AS max_pct, 10 AS grade_points, 'Outstanding'              AS description FROM DUAL UNION ALL
    SELECT 'A',                80.00,            89.99,              9,                  'Excellent'                             FROM DUAL UNION ALL
    SELECT 'B+',               70.00,            79.99,              8,                  'Very Good'                             FROM DUAL UNION ALL
    SELECT 'B',                60.00,            69.99,              7,                  'Good'                                  FROM DUAL UNION ALL
    SELECT 'C',                50.00,            59.99,              6,                  'Average'                               FROM DUAL UNION ALL
    SELECT 'D',                40.00,            49.99,              5,                  'Pass'                                  FROM DUAL UNION ALL
    SELECT 'F',                 0.00,            39.99,              0,                  'Fail / Absent / Detained'              FROM DUAL
) src
ON (tgt.grade_code = src.grade_code)
WHEN MATCHED THEN
    UPDATE SET tgt.min_pct      = src.min_pct,
               tgt.max_pct      = src.max_pct,
               tgt.grade_points = src.grade_points,
               tgt.description  = src.description
WHEN NOT MATCHED THEN
    INSERT (grade_code, min_pct, max_pct, grade_points, description)
    VALUES (src.grade_code, src.min_pct, src.max_pct, src.grade_points, src.description);

-- -----------------------------------------------------------------------------
-- 2. IDEMPOTENT SEED: DIM_EXAM_TERM
-- -----------------------------------------------------------------------------
MERGE INTO DIM_EXAM_TERM tgt
USING (
    SELECT '2025-S3' AS term_id, '2025-26' AS academic_year, 'Sem-3' AS semester,
           DATE '2025-07-01' AS term_start_date, DATE '2025-12-15' AS term_end_date, 'N' AS is_current_term FROM DUAL UNION ALL
    SELECT '2026-S4',            '2025-26',                  'Sem-4',
           DATE '2026-01-05',                    DATE '2026-06-15',                 'Y'                     FROM DUAL
) src
ON (tgt.term_id = src.term_id)
WHEN MATCHED THEN
    UPDATE SET tgt.academic_year   = src.academic_year,
               tgt.semester        = src.semester,
               tgt.term_start_date = src.term_start_date,
               tgt.term_end_date   = src.term_end_date,
               tgt.is_current_term = src.is_current_term
WHEN NOT MATCHED THEN
    INSERT (term_id, academic_year, semester, term_start_date, term_end_date, is_current_term)
    VALUES (src.term_id, src.academic_year, src.semester, src.term_start_date, src.term_end_date, src.is_current_term);

-- -----------------------------------------------------------------------------
-- 3. IDEMPOTENT SEED: DIM_SUBJECT
-- -----------------------------------------------------------------------------
MERGE INTO DIM_SUBJECT tgt
USING (
    SELECT 'CS401' AS subject_code, 'Database Management Systems' AS subject_name, 100 AS max_marks, 4 AS credits, 'Dr. Kavita Rao'      AS subject_lead FROM DUAL UNION ALL
    SELECT 'CS402',                 'Python & Data Analytics',                     100,              4,              'Prof. Rajesh Verma'                  FROM DUAL UNION ALL
    SELECT 'CS403',                 'Operating Systems',                           100,              4,              'Dr. Sanjay Kulkarni'                 FROM DUAL UNION ALL
    SELECT 'CS404',                 'Computer Networks',                           100,              3,              'Prof. Meenakshi Iyer'                FROM DUAL UNION ALL
    SELECT 'CS405',                 'Engineering Mathematics IV',                  100,              3,              'Dr. Amitava Bose'                    FROM DUAL
) src
ON (tgt.subject_code = src.subject_code)
WHEN MATCHED THEN
    UPDATE SET tgt.subject_name = src.subject_name,
               tgt.max_marks    = src.max_marks,
               tgt.credits      = src.credits,
               tgt.subject_lead = src.subject_lead
WHEN NOT MATCHED THEN
    INSERT (subject_code, subject_name, max_marks, credits, subject_lead)
    VALUES (src.subject_code, src.subject_name, src.max_marks, src.credits, src.subject_lead);

-- -----------------------------------------------------------------------------
-- 4. ORACLE EXTERNAL TABLE DEFINITIONS (Points to Python ETL processed/ folder)
--    Run as DBA once: CREATE OR REPLACE DIRECTORY ETL_DATA_DIR AS '/opt/etl/processed';
-- -----------------------------------------------------------------------------
CREATE TABLE EXT_DIM_STUDENT (
    student_id       VARCHAR2(15),
    student_name     VARCHAR2(100),
    department       VARCHAR2(20),
    section          VARCHAR2(5),
    batch_year       VARCHAR2(10),
    faculty_advisor  VARCHAR2(100),
    email            VARCHAR2(150)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY ETL_DATA_DIR
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('dim_student.csv')
) REJECT LIMIT 0;

CREATE TABLE EXT_CLEAN_ATTENDANCE (
    student_id             VARCHAR2(15),
    term_id                VARCHAR2(15),
    academic_year          VARCHAR2(15),
    semester               VARCHAR2(15),
    total_classes          NUMBER(5),
    classes_attended       NUMBER(5),
    medical_leave_approved NUMBER(3)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY ETL_DATA_DIR
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('clean_student_attendance.csv')
) REJECT LIMIT 0;

CREATE TABLE EXT_CLEAN_MARKS (
    student_id      VARCHAR2(15),
    subject_code    VARCHAR2(15),
    term_id         VARCHAR2(15),
    internal_marks  NUMBER(5,2),
    external_marks  NUMBER(5,2),
    marks_obtained  NUMBER(5,2),
    is_absent       CHAR(1),
    subject_status  VARCHAR2(10),
    dq_flag         VARCHAR2(60),
    exam_date       VARCHAR2(20)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY ETL_DATA_DIR
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('clean_student_marks.csv')
) REJECT LIMIT 0;

-- -----------------------------------------------------------------------------
-- 5. IDEMPOTENT MERGE LOADS (DIM_STUDENT, FACT_ATTENDANCE, FACT_SUBJECT_MARKS)
-- -----------------------------------------------------------------------------
MERGE INTO DIM_STUDENT tgt
USING EXT_DIM_STUDENT src
ON (tgt.student_id = src.student_id)
WHEN MATCHED THEN
    UPDATE SET tgt.student_name    = src.student_name,
               tgt.department      = src.department,
               tgt.section         = src.section,
               tgt.batch_year      = src.batch_year,
               tgt.faculty_advisor = src.faculty_advisor,
               tgt.email           = src.email
WHEN NOT MATCHED THEN
    INSERT (student_id, student_name, department, section, batch_year, faculty_advisor, email)
    VALUES (src.student_id, src.student_name, src.department, src.section, src.batch_year, src.faculty_advisor, src.email);

-- Consistent LEAST() clamping applied identically to attended, pct, flag & shortfall
MERGE INTO FACT_ATTENDANCE tgt
USING (
    SELECT student_id,
           term_id,
           total_classes,
           LEAST(classes_attended, total_classes) AS capped_att,
           medical_leave_approved,
           ROUND(LEAST(classes_attended, total_classes) / total_classes * 100, 2) AS att_pct,
           ROUND(LEAST(LEAST(classes_attended, total_classes) + medical_leave_approved, total_classes) / total_classes * 100, 2) AS att_pct_ml,
           CASE
               WHEN LEAST(classes_attended, total_classes) / total_classes * 100 < 75.0
               THEN 'LOW_ATTENDANCE' ELSE 'OK'
           END AS att_flag,
           GREATEST(0, CEIL(0.75 * total_classes) - LEAST(classes_attended, total_classes)) AS cls_short
    FROM EXT_CLEAN_ATTENDANCE
) src
ON (tgt.student_id = src.student_id AND tgt.term_id = src.term_id)
WHEN MATCHED THEN
    UPDATE SET tgt.total_classes          = src.total_classes,
               tgt.classes_attended       = src.capped_att,
               tgt.medical_leave_approved = src.medical_leave_approved,
               tgt.attendance_pct         = src.att_pct,
               tgt.attendance_pct_with_ml = src.att_pct_ml,
               tgt.attendance_flag        = src.att_flag,
               tgt.classes_short          = src.cls_short
WHEN NOT MATCHED THEN
    INSERT (student_id, term_id, total_classes, classes_attended, medical_leave_approved,
            attendance_pct, attendance_pct_with_ml, attendance_flag, classes_short)
    VALUES (src.student_id, src.term_id, src.total_classes, src.capped_att, src.medical_leave_approved,
            src.att_pct, src.att_pct_ml, src.att_flag, src.cls_short);

MERGE INTO FACT_SUBJECT_MARKS tgt
USING (
    SELECT student_id, subject_code, term_id, internal_marks, external_marks,
           marks_obtained, is_absent, subject_status, dq_flag,
           TO_DATE(exam_date, 'YYYY-MM-DD') AS exam_dt
    FROM EXT_CLEAN_MARKS
) src
ON (tgt.student_id = src.student_id AND tgt.subject_code = src.subject_code AND tgt.term_id = src.term_id)
WHEN MATCHED THEN
    UPDATE SET tgt.internal_marks = src.internal_marks,
               tgt.external_marks = src.external_marks,
               tgt.marks_obtained = src.marks_obtained,
               tgt.is_absent      = src.is_absent,
               tgt.subject_status = src.subject_status,
               tgt.dq_flag        = src.dq_flag,
               tgt.exam_date      = src.exam_dt
WHEN NOT MATCHED THEN
    INSERT (student_id, subject_code, term_id, internal_marks, external_marks,
            marks_obtained, is_absent, subject_status, dq_flag, exam_date)
    VALUES (src.student_id, src.subject_code, src.term_id, src.internal_marks, src.external_marks,
            src.marks_obtained, src.is_absent, src.subject_status, src.dq_flag, src.exam_dt);

COMMIT;
