-- =============================================================================
-- SQL*Loader Control File: clean_student_attendance.ctl
-- Usage: sqlldr userid=user/pass@ORCL control=sql/loader/clean_student_attendance.ctl
-- =============================================================================
OPTIONS (SKIP=1, ERRORS=0, DIRECT=FALSE)
LOAD DATA
INFILE '../../data/processed/clean_student_attendance.csv'
BADFILE '../../logs/clean_attendance.bad'
DISCARDFILE '../../logs/clean_attendance.dsc'
TRUNCATE INTO TABLE STG_CLEAN_ATTENDANCE_LOAD
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    student_id              CHAR(15),
    term_id                 CHAR(15),
    academic_year           CHAR(15),
    semester                CHAR(15),
    total_classes           INTEGER EXTERNAL,
    classes_attended        INTEGER EXTERNAL,
    medical_leave_approved  INTEGER EXTERNAL
)
