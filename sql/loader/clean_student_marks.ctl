-- =============================================================================
-- SQL*Loader Control File: clean_student_marks.ctl
-- Usage: sqlldr userid=user/pass@ORCL control=sql/loader/clean_student_marks.ctl
-- =============================================================================
OPTIONS (SKIP=1, ERRORS=0, DIRECT=FALSE)
LOAD DATA
INFILE '../../data/processed/clean_student_marks.csv'
BADFILE '../../logs/clean_marks.bad'
DISCARDFILE '../../logs/clean_marks.dsc'
TRUNCATE INTO TABLE STG_CLEAN_MARKS_LOAD
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    student_id       CHAR(15),
    subject_code     CHAR(15),
    term_id          CHAR(15),
    internal_marks   DECIMAL EXTERNAL,
    external_marks   DECIMAL EXTERNAL,
    marks_obtained   DECIMAL EXTERNAL,
    is_absent        CHAR(1),
    subject_status   CHAR(10),
    dq_flag          CHAR(60),
    exam_date        DATE "YYYY-MM-DD"
)
