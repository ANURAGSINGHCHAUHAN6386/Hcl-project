# Power BI Data Model & 4-Page Dashboard Specification

## 1. Import Sources (CSV or Direct Oracle Views)
- `data/processed/dim_student.csv` → `dim_student` (120 rows)
- `data/processed/dim_subject.csv` → `dim_subject` (5 rows)
- `data/processed/student_summary_results.csv` → `student_summary_results` (120 rows, Current Term `2026-S4`)
- `data/processed/student_results_all_terms.csv` → `student_results_all_terms` (240 rows, Sem-3 & Sem-4)
- `data/processed/merged_subject_performance.csv` → `merged_subject_performance` (1,200 rows)
- Import theme: **View → Themes → Browse for themes → `powerbi/theme_hcl_executive.json`**
- Add What-If Parameter: **Modeling → New parameter → Numeric range** (`ThresholdParam`: Min 60, Max 85, Increment 1, Default 75)

## 2. Star-Schema Relationship Matrix
| From Table (1) | From Key | To Table (*) | To Key | Cardinality | Cross-Filter |
|---|---|---|---|---|---|
| `dim_student` | `student_id` | `student_summary_results` | `student_id` | 1 : 1 | Single |
| `dim_student` | `student_id` | `student_results_all_terms` | `student_id` | 1 : * | Single |
| `dim_student` | `student_id` | `merged_subject_performance` | `student_id` | 1 : * | Single |
| `dim_subject` | `subject_code` | `merged_subject_performance` | `subject_code` | 1 : * | Single |

## 3. Recommended 4-Page Layout
1. **Page 1 — Executive Overview:** 6 KPI cards, Department Pass Rate vs Avg Score, Grade Distribution, Result Eligibility Donut, Sem-3→Sem-4 Growth Arrow Cards, Slicers (Dept, Section, Status, Attendance Flag).
2. **Page 2 — Attendance & Detention Risk:** Attendance vs Marks Scatter Quadrant (reference lines at 75% & 40%), What-If Attendance Threshold Slider (60%–85%), Medical-Leave Recoverable Table (`ml_recovered_flag = 'Y'`), Low-Attendance Alert Queue.
3. **Page 3 — Subject & Faculty Analytics:** Subject Pass Rate & Difficulty Index bars, Internal vs External Score Decomposition, Subject-to-Subject Correlation Heatmap, Drill-down Hierarchy (`Department → Section → Student → Subject`).
4. **Page 4 — Merit Leaderboard & Student Drill-Down:** Top 10 Tie-Aware Leaderboard (`RANK` vs `DENSE_RANK`), Department Toppers Matrix, Searchable Full 120-Student Table with Risk Tier badges.
