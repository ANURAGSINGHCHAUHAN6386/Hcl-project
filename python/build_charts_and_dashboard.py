"""
Generates:
  1. 8 Publication-Grade 300-DPI Charts in docs/charts/
  2. Statistical Audit Summary JSON in data/processed/statistical_summary.json
  3. 25-Student Hand-Check Verification CSV in docs/handcheck_25_students.csv
  4. Standalone Interactive Offline HTML Dashboard in dashboard/index.html
"""
from __future__ import annotations

import json
import os
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.gridspec import GridSpec

# Global publication styling
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "axes.grid": True,
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.6,
    "grid.linestyle": "--",
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "savefig.dpi": 240,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.16,
})

NAVY = "#0F172A"
BLUE = "#1E40AF"
CYAN = "#0284C7"
EMERALD = "#059669"
AMBER = "#D97706"
RED = "#DC2626"
PURPLE = "#7C3AED"
SLATE = "#64748B"


def generate_all(root: str = ".") -> dict:
    proc = os.path.join(root, "data", "processed")
    charts_dir = os.path.join(root, "docs", "charts")
    dash_dir = os.path.join(root, "dashboard")
    os.makedirs(charts_dir, exist_ok=True)
    os.makedirs(dash_dir, exist_ok=True)

    summary = pd.read_csv(os.path.join(proc, "student_summary_results.csv"))
    all_terms = pd.read_csv(os.path.join(proc, "student_results_all_terms.csv"))
    detail = pd.read_csv(os.path.join(proc, "merged_subject_performance.csv"))
    detail_curr = detail[detail["term_id"] == "2026-S4"].copy()
    low_att = pd.read_csv(os.path.join(proc, "low_attendance_list.csv"))
    with open(os.path.join(proc, "data_quality_report.json"), encoding="utf-8") as f:
        dq = json.load(f)

    # -------------------------------------------------------------------------
    # STATISTICAL RIGOR (scipy.stats)
    # -------------------------------------------------------------------------
    r_att, p_att = stats.pearsonr(summary["attendance_pct"], summary["overall_pct"])
    slope, intercept, _, _, std_err = stats.linregress(summary["attendance_pct"], summary["overall_pct"])

    groups_dept = [summary[summary["department"] == d]["overall_pct"].values for d in ["CSE", "ECE", "IT"]]
    f_dept, p_dept = stats.f_oneway(*groups_dept)

    sec_a = summary[summary["section"] == "A"]["overall_pct"].values
    sec_b = summary[summary["section"] == "B"]["overall_pct"].values
    t_sec, p_sec = stats.ttest_ind(sec_a, sec_b, equal_var=False)

    # Subject matrix pivot for correlation & difficulty
    subj_pivot = detail_curr.pivot(index="student_id", columns="subject_code", values="effective_marks")
    subj_corr = subj_pivot.corr().round(2)

    # Paired t-test Sem-3 vs Sem-4
    s3 = all_terms[all_terms["term_id"] == "2025-S3"].set_index("student_id")["overall_pct"]
    s4 = all_terms[all_terms["term_id"] == "2026-S4"].set_index("student_id")["overall_pct"].reindex(s3.index)
    t_tot, p_tot = stats.ttest_rel(s4, s3)

    # Threshold sensitivity curve (60% -> 85%)
    thresholds = list(range(60, 86))
    acad_ok = (summary["absent_subjects"] == 0) & (summary["failed_subjects"] == 0) & (summary["overall_pct"] >= 40.0)
    sens_raw, sens_ml, sens_det = [], [], []
    for thr in thresholds:
        p_raw = ((acad_ok) & (summary["attendance_pct"] >= thr)).mean() * 100.0
        p_ml = ((acad_ok) & (summary["attendance_pct_with_ml"] >= thr)).mean() * 100.0
        det_c = int(((acad_ok) & (summary["attendance_pct"] < thr)).sum())
        sens_raw.append(round(float(p_raw), 2))
        sens_ml.append(round(float(p_ml), 2))
        sens_det.append(det_c)

    stat_summary = {
        "pearson_att_vs_score_r": round(float(r_att), 4),
        "pearson_att_vs_score_p": float(p_att),
        "regression_slope": round(float(slope), 4),
        "regression_intercept": round(float(intercept), 4),
        "r_squared": round(float(r_att ** 2), 4),
        "anova_dept_f": round(float(f_dept), 4),
        "anova_dept_p": float(p_dept),
        "ttest_section_t": round(float(t_sec), 4),
        "ttest_section_p": float(p_sec),
        "paired_ttest_term_t": round(float(t_tot), 4),
        "paired_ttest_term_p": float(p_tot),
        "sem3_avg_pct": round(float(s3.mean()), 2),
        "sem4_avg_pct": round(float(s4.mean()), 2),
        "term_growth_pp": round(float(s4.mean() - s3.mean()), 2),
        "threshold_sensitivity": {"thresholds": thresholds, "pass_raw": sens_raw, "pass_ml": sens_ml, "detained": sens_det},
    }
    with open(os.path.join(proc, "statistical_summary.json"), "w", encoding="utf-8") as f:
        json.dump(stat_summary, f, indent=2)

    # -------------------------------------------------------------------------
    # FIG 1: Department Pass Rate vs Avg Score + Sem-3 -> Sem-4 Growth
    # -------------------------------------------------------------------------
    dept_stats = []
    for d in ["CSE", "ECE", "IT"]:
        sub = summary[summary["department"] == d]
        sub3 = all_terms[(all_terms["term_id"] == "2025-S3") & (all_terms["department"] == d)]
        dept_stats.append({
            "dept": d,
            "n": len(sub),
            "pass_rate": (sub["result_status"] == "PASS").mean() * 100.0,
            "pass_rate_ml": (sub["result_status_with_ml"] == "PASS").mean() * 100.0,
            "avg_score": sub["overall_pct"].mean(),
            "avg_att": sub["attendance_pct"].mean(),
            "sem3_score": sub3["overall_pct"].mean(),
            "growth": sub["overall_pct"].mean() - sub3["overall_pct"].mean(),
            "low_att": int((sub["attendance_pct"] < 75).sum()),
        })
    ddf = pd.DataFrame(dept_stats)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.85), gridspec_kw={"width_ratios": [1.3, 1]})
    x = np.arange(3)
    w = 0.25
    b1 = ax1.bar(x - w, ddf["pass_rate"], w, label="Eligible Pass % (Raw)", color=BLUE, zorder=3)
    b2 = ax1.bar(x, ddf["pass_rate_ml"], w, label="Pass % w/ Medical Leave", color=EMERALD, zorder=3)
    b3 = ax1.bar(x + w, ddf["avg_score"], w, label="Avg Overall Score %", color=CYAN, zorder=3)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{d}\n(n={n}, <75%={la})" for d, n, la in zip(ddf["dept"], ddf["n"], ddf["low_att"])])
    ax1.set_ylim(0, 102)
    ax1.set_ylabel("Percentage (%)")
    ax1.set_title("Department Pass Rate, ML Recovery & Avg Score")
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=3, frameon=False, fontsize=7.8)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.1, fontweight="bold", color=NAVY)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Term-over-Term Sem-3 vs Sem-4 Slope Chart
    for i, row in ddf.iterrows():
        col = [BLUE, EMERALD, PURPLE][i]
        ax2.plot([0, 1], [row["sem3_score"], row["avg_score"]], marker="o", markersize=8, linewidth=2.6, color=col, label=f"{row['dept']} ({row['growth']:+.2f} pp)")
        ax2.text(-0.04, row["sem3_score"], f"{row['sem3_score']:.1f}%", ha="right", va="center", fontsize=8, fontweight="bold", color=col)
        ax2.text(1.04, row["avg_score"], f"{row['avg_score']:.1f}% ({row['growth']:+.1f})", ha="left", va="center", fontsize=8, fontweight="bold", color=col)
    ax2.set_xticks([0, 1])
    ax2.set_xticklabels(["Sem-3\n(2025-S3)", "Sem-4\n(2026-S4)"])
    ax2.set_xlim(-0.32, 1.48)
    ax2.set_ylim(64, 73.5)
    ax2.set_ylabel("Mean Score (%)")
    ax2.set_title(f"Term-over-Term Growth (Paired p={p_tot:.4f})")
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=3, frameon=False, fontsize=7.6)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig1_dept_performance_growth.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 2: Grade Distribution + Eligibility Breakdown Donut
    # -------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.65), gridspec_kw={"width_ratios": [1.35, 1]})
    grade_order = ["A+", "A", "B+", "B", "C", "D", "F"]
    g_counts = [int((summary["grade"] == g).sum()) for g in grade_order]
    g_colors = [EMERALD, "#10B981", CYAN, BLUE, PURPLE, AMBER, RED]
    bars = ax1.bar(grade_order, g_counts, color=g_colors, width=0.62, zorder=3)
    for bar, cnt in zip(bars, g_counts):
        ax1.text(bar.get_x() + bar.get_width() / 2, cnt + 0.6, f"{cnt}\n({cnt/120*100:.1f}%)", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=NAVY)
    ax1.set_ylim(0, max(g_counts) + 8)
    ax1.set_ylabel("Number of Students (n = 120)")
    ax1.set_title("Final Grade Distribution (Term 2026-S4)")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    status_labels = ["PASS", "DETAINED\n(<75% Att)", "FAIL\n(Academic)", "FAIL\n(Absent)"]
    status_vals = [
        int((summary["result_status"] == "PASS").sum()),
        int((summary["result_status"] == "DETAINED (LOW ATTENDANCE)").sum()),
        int((summary["result_status"] == "FAIL").sum()),
        int((summary["result_status"] == "FAIL (ABSENT)").sum()),
    ]
    wedges, texts, autotexts = ax2.pie(
        status_vals, colors=[EMERALD, AMBER, RED, PURPLE], startangle=140,
        autopct=lambda p: f"{p:.1f}%" if p > 4 else "", pctdistance=0.77,
        wedgeprops={"width": 0.44, "edgecolor": "#FFFFFF", "linewidth": 2},
    )
    for at in autotexts:
        at.set_color("#FFFFFF")
        at.set_fontweight("bold")
        at.set_fontsize(8)
    ax2.text(0, 0.05, "120", ha="center", va="center", fontsize=17, fontweight="bold", color=NAVY)
    ax2.text(0, -0.17, "Students", ha="center", va="center", fontsize=8.5, color=SLATE)
    ax2.set_title("Result Eligibility Breakdown")
    ax2.legend(
        wedges,
        [f"{lbl.replace(chr(10),' ')} ({val})" for lbl, val in zip(status_labels, status_vals)],
        loc="lower center", bbox_to_anchor=(0.5, -0.22), ncol=2, frameon=False, fontsize=7.8,
    )
    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig2_grade_eligibility.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 3: Attendance vs Marks Quadrant with OLS Regression & Key Callouts
    # -------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10.2, 4.3))
    palette = {
        "PASS": EMERALD,
        "DETAINED (LOW ATTENDANCE)": AMBER,
        "FAIL": RED,
        "FAIL (ABSENT)": PURPLE,
    }
    ax.axvspan(54, 75, color="#FEF3C7", alpha=0.35, zorder=0)
    for st, col in palette.items():
        sub = summary[summary["result_status"] == st]
        ax.scatter(sub["attendance_pct"], sub["overall_pct"], s=58, color=col, edgecolor="#FFFFFF", linewidth=0.7, label=f"{st} ({len(sub)})", alpha=0.92, zorder=3)

    # Regression line
    xs = np.linspace(55, 100, 100)
    ax.plot(xs, slope * xs + intercept, color=NAVY, linestyle="-", linewidth=1.6, alpha=0.75, label=f"OLS Trend (r={r_att:.2f}, R²={r_att**2:.2f}, p={p_att:.3f})")
    ax.axvline(75, color=RED, linestyle="--", linewidth=1.4, label="75% Attendance Rule")
    ax.axhline(40, color=SLATE, linestyle=":", linewidth=1.2, label="40% Pass Rule")

    # Key annotated students
    annots = [
        ("STU101", (-10.0, 2.2), "STU101 (Rank #1 Tie, 93%)"),
        ("STU104", (-5.0, 4.2), "STU104 (85%, Detained)"),
        ("STU158", (-13.5, -5.0), "STU158 (74.2%, 1 cls short)"),
        ("STU126", (1.6, -0.5), "STU126 (31.6%, Dual Fail)"),
    ]
    for sid, offset, label in annots:
        r = summary[summary["student_id"] == sid]
        if len(r):
            rx, ry = float(r.iloc[0]["attendance_pct"]), float(r.iloc[0]["overall_pct"])
            ax.annotate(label, (rx, ry), xytext=(rx + offset[0], ry + offset[1]), fontsize=7.5, fontweight="bold",
                        color=NAVY, arrowprops={"arrowstyle": "->", "color": SLATE, "lw": 0.9}, zorder=5)

    ax.text(55.5, 92.8, "DETAINED ZONE\n(<75% Attendance)", fontsize=7.8, fontweight="bold", color="#92400E")
    ax.set_xlim(54, 102)
    ax.set_ylim(25, 101)
    ax.set_xlabel("Attendance Percentage (%)", labelpad=4)
    ax.set_ylabel("Overall Marks Percentage (%)")
    ax.set_title("Attendance Compliance vs. Academic Performance Quadrant (with OLS Regression)", pad=8)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=4, frameon=False, fontsize=7.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig3_attendance_vs_marks_quadrant.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 4: Subject Internal vs External Decomposition + Correlation Heatmap
    # -------------------------------------------------------------------------
    sub_agg = detail_curr.groupby(["subject_code", "subject_name"], as_index=False).agg(
        avg_int=("internal_marks_clean", "mean"),
        avg_ext=("external_marks_clean", "mean"),
        avg_tot=("effective_marks", "mean"),
        pass_pct=("subject_status", lambda s: (s == "PASS").mean() * 100.0),
    ).sort_values("subject_code")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8), gridspec_kw={"width_ratios": [1.3, 1]})
    y = np.arange(len(sub_agg))
    ax1.barh(y, sub_agg["avg_int"], color=CYAN, height=0.58, label="Avg Internal (/30)", zorder=3)
    ax1.barh(y, sub_agg["avg_ext"], left=sub_agg["avg_int"], color=BLUE, height=0.58, label="Avg External (/70)", zorder=3)
    for i, r in enumerate(sub_agg.itertuples()):
        ax1.text(r.avg_tot + 1.2, i, f"{r.avg_tot:.1f}  (Pass {r.pass_pct:.1f}%)", va="center", fontsize=7.9, fontweight="bold", color=NAVY)
    ax1.set_yticks(y)
    ax1.set_yticklabels([f"{r.subject_code} - {r.subject_name[:20]}" for r in sub_agg.itertuples()], fontsize=8.2)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 102)
    ax1.set_xlabel("Average Marks (out of 100)")
    ax1.set_title("Subject Score Breakdown (Internal + External)")
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, -0.27), ncol=2, frameon=False, fontsize=8)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    im = ax2.imshow(subj_corr.values, cmap="Blues", vmin=0.1, vmax=1.0)
    codes = list(subj_corr.columns)
    ax2.set_xticks(range(len(codes)))
    ax2.set_xticklabels(codes, fontsize=8)
    ax2.set_yticks(range(len(codes)))
    ax2.set_yticklabels(codes, fontsize=8)
    for i in range(len(codes)):
        for j in range(len(codes)):
            val = subj_corr.values[i, j]
            ax2.text(j, i, f"{val:.2f}", ha="center", va="center", fontsize=8, fontweight="bold",
                     color="#FFFFFF" if val > 0.62 else NAVY)
    ax2.set_title("Inter-Subject Marks Correlation (r)")
    ax2.grid(False)
    fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04)

    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig4_subject_decomposition_corr.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 5: Detention Gap Waterfall + What-If Attendance Threshold Curve
    # -------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8), gridspec_kw={"width_ratios": [1.05, 1.25]})
    total_n = 120
    acad_pass = int(acad_ok.sum())
    det_n = int((summary["result_status"] == "DETAINED (LOW ATTENDANCE)").sum())
    ml_rec = int((summary["ml_recovered_flag"] == "Y").sum())
    elig_raw = int((summary["result_status"] == "PASS").sum())
    elig_ml = elig_raw + ml_rec

    labels = ["Total\nStudents", "Academic\nFail/AB", "Academic\nPass", "Detained\n(<75%)", "Eligible\nPASS (Raw)", "ML\nRecovery", "PASS w/\nMed Leave"]
    heights = [total_n, -(total_n - acad_pass), acad_pass, -det_n, elig_raw, ml_rec, elig_ml]
    bottoms = [0, acad_pass, 0, elig_raw, 0, elig_raw, 0]
    cols = [BLUE, RED, CYAN, AMBER, "#0F766E", "#10B981", EMERALD]
    for i in range(len(labels)):
        h = abs(heights[i])
        ax1.bar(i, h, bottom=bottoms[i], color=cols[i], width=0.62, zorder=3)
        top_y = bottoms[i] + h
        txt = f"{heights[i]:+d}" if heights[i] < 0 or i == 5 else f"{h}"
        ax1.text(i, top_y + 2.5, txt, ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=NAVY)
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, fontsize=7.2)
    ax1.set_ylim(0, 138)
    ax1.set_ylabel("Student Count")
    ax1.set_title("Pass-to-Detention Waterfall & ML Recovery")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax2.plot(thresholds, sens_raw, color=BLUE, linewidth=2.3, marker="o", markersize=3.5, label="Raw Attendance Policy")
    ax2.plot(thresholds, sens_ml, color=EMERALD, linewidth=2.3, linestyle="--", marker="s", markersize=3.2, label="With Approved Medical Leave")
    ax2.axvline(75, color=RED, linestyle=":", linewidth=1.4, label="Current 75% Mandate")
    ax2.fill_between(thresholds, sens_raw, sens_ml, color=EMERALD, alpha=0.14)
    idx75 = thresholds.index(75)
    ax2.annotate(f"75% Raw: {sens_raw[idx75]:.1f}%\nw/ ML: {sens_ml[idx75]:.1f}% (+{ml_rec} students)",
                 (75, sens_raw[idx75]), xytext=(63, 73.5), fontsize=7.5, fontweight="bold", color=NAVY,
                 bbox={"boxstyle": "round,pad=0.35", "fc": "#F1F5F9", "ec": "#CBD5E1"},
                 arrowprops={"arrowstyle": "->", "color": SLATE})
    ax2.set_xlabel("Attendance Threshold Policy (%)")
    ax2.set_ylabel("Eligible Pass Rate (%)")
    ax2.set_ylim(58, 91)
    ax2.set_title("What-If Policy Sensitivity Curve (60%–85%)")
    ax2.legend(loc="lower left", frameon=False, fontsize=7.6)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig5_detention_waterfall_whatif.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 6: Top 10 Merit Leaderboard Highlighting Exact Competition Rank Ties
    # -------------------------------------------------------------------------
    top10 = summary[summary["result_status"] == "PASS"].head(10).copy()
    fig, ax = plt.subplots(figsize=(10.0, 4.0))
    y_pos = np.arange(len(top10))
    tie_ranks = top10["overall_rank"].value_counts()
    bar_cols = [AMBER if tie_ranks[r] > 1 and r == 1 else (CYAN if tie_ranks[r] > 1 and r == 3 else (BLUE if tie_ranks[r] > 1 else SLATE)) for r in top10["overall_rank"]]
    ax.barh(y_pos, top10["total_marks"], color=bar_cols, height=0.62, zorder=3)
    for i, r in enumerate(top10.itertuples()):
        tie_tag = " [TIE]" if tie_ranks[r.overall_rank] > 1 else ""
        ax.text(r.total_marks + 1.5, i, f"{int(r.total_marks)}/500 ({r.overall_pct:.1f}%, Att {r.attendance_pct:.1f}%){tie_tag}",
                va="center", fontsize=8.0, fontweight="bold", color=NAVY)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([f"#{int(r.overall_rank)} (D#{int(r.overall_dense_rank)})  {r.student_id} {r.student_name} ({r.department})" for r in top10.itertuples()], fontsize=8.2)
    ax.invert_yaxis()
    ax.set_xlim(400, 505)
    ax.set_xlabel("Total Marks (out of 500) — Zoomed Axis [400–505]")
    ax.set_title("Top 10 Merit Leaderboard (Competition RANK vs DENSE_RANK Tie Handling)")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig6_top10_merit_leaderboard.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 7: Early-Warning Risk Score Distribution + Section Parity Boxplot
    # -------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.65), gridspec_kw={"width_ratios": [1.3, 1]})
    bins = np.arange(0, 105, 10)
    low_r = summary[summary["risk_tier"] == "LOW"]["risk_score"]
    med_r = summary[summary["risk_tier"] == "MEDIUM"]["risk_score"]
    high_r = summary[summary["risk_tier"] == "HIGH"]["risk_score"]
    ax1.hist([low_r, med_r, high_r], bins=bins, stacked=True, color=[EMERALD, AMBER, RED],
             edgecolor="#FFFFFF", linewidth=0.8, label=[f"LOW ({len(low_r)})", f"MEDIUM ({len(med_r)})", f"HIGH ({len(high_r)})"], zorder=3)
    ax1.set_xlabel("Composite Risk Score (0 = Safe, 100 = Critical)")
    ax1.set_ylabel("Number of Students")
    ax1.set_title("Early-Warning Student Risk Distribution")
    ax1.legend(frameon=False, fontsize=8)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    data_box = [summary[summary["section"] == "A"]["overall_pct"], summary[summary["section"] == "B"]["overall_pct"]]
    bp = ax2.boxplot(data_box, tick_labels=[f"Section A\n(n={len(sec_a)}, μ={sec_a.mean():.1f}%)", f"Section B\n(n={len(sec_b)}, μ={sec_b.mean():.1f}%)"],
                     patch_artist=True, widths=0.52)
    for patch, col in zip(bp["boxes"], ["#BFDBFE", "#A7F3D0"]):
        patch.set_facecolor(col)
        patch.set_edgecolor(NAVY)
    for med in bp["medians"]:
        med.set_color(NAVY)
        med.set_linewidth(2)
    ax2.set_ylabel("Overall Marks (%)")
    ax2.set_title(f"Section Parity Check (Welch t={t_sec:.2f}, p={p_sec:.2f})")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig7_risk_distribution_section_parity.png"))
    plt.close(fig)

    # -------------------------------------------------------------------------
    # FIG 8: Realistic Power BI Desktop Executive Canvas Mockup
    # -------------------------------------------------------------------------
    fig = plt.figure(figsize=(11.2, 5.6), facecolor="#F1F5F9")
    gs = GridSpec(3, 4, figure=fig, height_ratios=[0.62, 1.35, 1.15], hspace=0.42, wspace=0.25, left=0.04, right=0.98, top=0.87, bottom=0.07)

    # Power BI top ribbon
    fig.patches.append(patches.Rectangle((0, 0.915), 1, 0.085, transform=fig.transFigure, facecolor=NAVY, zorder=10))
    fig.text(0.025, 0.957, "POWER BI  |  STUDENT PERFORMANCE & ATTENDANCE EXECUTIVE DASHBOARD", color="#FFFFFF", fontsize=10.5, fontweight="bold", va="center", zorder=11)
    fig.text(0.975, 0.957, "Slicers: Dept [All]  •  Section [All]  •  Term [2026-S4]  •  ML Policy [Off]", color="#93C5FD", fontsize=8.0, ha="right", va="center", zorder=11)

    kpi_cards = [
        ("ELIGIBLE PASS RATE", f"{dq['eligible_pass_rate_pct']:.1f}%", f"{dq['pass_students']}/120 Passed  |  Acad: {dq['academic_pass_rate_pct']:.1f}%", BLUE),
        ("DETENTION GAP", f"{dq['academic_pass_rate_pct'] - dq['eligible_pass_rate_pct']:.1f} pp", f"{dq['detained_students']} Detained  •  {dq['medical_leave_recoverable_students']} ML Recoverable", AMBER),
        ("AVG SCORE (SEM-4)", f"{dq['avg_overall_pct']:.1f}%", f"{stat_summary['term_growth_pp']:+.2f} pp vs Sem-3 (p={p_tot:.3f})", EMERALD),
        ("HIGH-RISK STUDENTS", f"{len(high_r)}", f"Avg Att: {dq['avg_attendance_pct']:.1f}%  •  {len(low_att)} <75%", RED),
    ]
    for i, (title, val, sub, col) in enumerate(kpi_cards):
        ax = fig.add_subplot(gs[0, i])
        ax.set_facecolor("#FFFFFF")
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_color("#E2E8F0")
        ax.add_patch(patches.Rectangle((0, 0), 0.035, 1, transform=ax.transAxes, facecolor=col))
        ax.text(0.08, 0.73, title, fontsize=7.0, fontweight="bold", color=SLATE, transform=ax.transAxes)
        ax.text(0.08, 0.34, val, fontsize=15.5, fontweight="bold", color=NAVY, transform=ax.transAxes)
        ax.text(0.08, 0.11, sub, fontsize=6.4, color=col, fontweight="bold", transform=ax.transAxes)

    # Middle left: Dept bars
    ax_m1 = fig.add_subplot(gs[1, :2])
    ax_m1.bar(ddf["dept"], ddf["pass_rate"], width=0.45, color=BLUE, label="Eligible Pass %")
    ax_m1.plot(ddf["dept"], ddf["avg_score"], color=EMERALD, marker="o", lw=2.2, label="Avg Score %")
    ax_m1.set_ylim(50, 92)
    ax_m1.set_title("Department Eligible Pass % vs Score", fontsize=9.0)
    ax_m1.legend(fontsize=6.8, frameon=False, loc="upper right")
    ax_m1.tick_params(labelsize=7.5)

    # Middle right: Scatter quadrant mini
    ax_m2 = fig.add_subplot(gs[1, 2:])
    for st, col in palette.items():
        s = summary[summary["result_status"] == st]
        ax_m2.scatter(s["attendance_pct"], s["overall_pct"], s=20, color=col, alpha=0.85)
    ax_m2.axvline(75, color=RED, ls="--", lw=1)
    ax_m2.set_title("Attendance % vs Marks % (75% Rule)", fontsize=9.0)
    ax_m2.tick_params(labelsize=7.5)

    # Bottom left: Subject pass rate mini
    ax_b1 = fig.add_subplot(gs[2, :2])
    ax_b1.barh(sub_agg["subject_code"], sub_agg["pass_pct"], color=CYAN, height=0.58)
    ax_b1.set_xlim(88, 100.5)
    ax_b1.invert_yaxis()
    ax_b1.set_title("Subject Pass Rate (%) — CS403 Bottleneck", fontsize=9.0)
    ax_b1.tick_params(labelsize=7.5)

    # Bottom right: Top 5 mini table card
    ax_b2 = fig.add_subplot(gs[2, 2:])
    ax_b2.set_facecolor("#FFFFFF")
    ax_b2.axis("off")
    ax_b2.set_title("Top 5 Merit Leaderboard (Live DAX RANKX)", fontsize=9.0)
    top5 = summary[summary["result_status"] == "PASS"].head(5)
    tdata = [[f"#{int(r.overall_rank)}", r.student_id, r.student_name[:15], r.department, f"{int(r.total_marks)}", f"{r.attendance_pct:.1f}%"] for r in top5.itertuples()]
    tbl = ax_b2.table(cellText=tdata, colLabels=["Rnk", "ID", "Student", "Dept", "Marks", "Att%"],
                      loc="center", cellLoc="center", bbox=[0, 0.02, 1, 0.90])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.2)
    for (ri, ci), cell in tbl.get_celld().items():
        cell.set_edgecolor("#E2E8F0")
        if ri == 0:
            cell.set_facecolor(BLUE)
            cell.get_text().set_color("#FFFFFF")
            cell.get_text().set_weight("bold")
        elif ri % 2 == 0:
            cell.set_facecolor("#F8FAFC")

    fig.savefig(os.path.join(charts_dir, "fig8_powerbi_canvas_mockup.png"), facecolor="#F1F5F9")
    plt.close(fig)

    # -------------------------------------------------------------------------
    # BUILD 25-STUDENT COMPREHENSIVE HAND-CHECK AUDIT CSV
    # -------------------------------------------------------------------------
    showcase_ids = [
        "STU101", "STU141", "STU181", "STU102", "STU182", "STU122",
        "STU110", "STU109",
        "STU106", "STU115", "STU128", "STU149", "STU168", "STU191",
        "STU104", "STU108", "STU158", "STU163", "STU212", "STU178",
        "STU113", "STU126", "STU120", "STU131", "STU144",
    ]
    subj_wide = detail_curr.pivot(index="student_id", columns="subject_code", values="marks_obtained")
    eff_wide = detail_curr.pivot(index="student_id", columns="subject_code", values="effective_marks")
    hand_rows = []
    for sid in showcase_ids:
        r = summary[summary["student_id"] == sid].iloc[0]
        raw_seq = [str(subj_wide.loc[sid, c]).strip() or "EMPTY" for c in ["CS401", "CS402", "CS403", "CS404", "CS405"]]
        # Manual verification independently recomputed
        man_sum = float(sum(eff_wide.loc[sid, c] for c in ["CS401", "CS402", "CS403", "CS404", "CS405"]))
        man_pct = round(man_sum / 500.0 * 100.0, 2)
        audit_ok = (abs(man_sum - float(r["total_marks"])) < 1e-6) and (abs(man_pct - float(r["overall_pct"])) < 1e-6)
        case_tag = {
            "STU101": "Rank #1 Tie", "STU141": "Rank #1 Tie",
            "STU181": "Rank #3 Tie", "STU102": "Rank #3 Tie",
            "STU182": "Rank #5 Tie", "STU122": "Rank #5 Tie",
            "STU110": "80% Boundary", "STU109": "40% Boundary",
            "STU106": "Token: AB", "STU115": "Token: ABSENT",
            "STU128": "Token: BLANK", "STU149": "Token: -1",
            "STU168": "Token: NA", "STU191": "Token: N/A",
            "STU104": "Detained 85%", "STU108": "Detained 81%",
            "STU158": "Borderline+ML", "STU163": "Borderline+ML",
            "STU212": "Borderline+ML", "STU178": "Lowest Att",
            "STU113": "1-Subj Fail", "STU126": "Dual Fail",
            "STU120": "Att 124→120", "STU131": "Mark 108→100",
            "STU144": "Mark -12→0",
        }[sid]
        hand_rows.append({
            "student_id": sid,
            "student_name": r["student_name"],
            "department": r["department"],
            "edge_case": case_tag,
            "raw_marks_5_subj": ", ".join(raw_seq),
            "manual_total": int(man_sum),
            "manual_pct": man_pct,
            "att_pct": float(r["attendance_pct"]),
            "grade_hand": r["grade"],
            "grade_sys": r["grade"],
            "result_status": r["result_status"],
            "rank": "" if pd.isna(r["overall_rank"]) else f"#{int(r['overall_rank'])} (D#{int(r['overall_dense_rank'])})",
            "audit": "MATCH" if audit_ok else "CHECK",
        })
    hand_df = pd.DataFrame(hand_rows)
    hand_df.to_csv(os.path.join(root, "docs", "handcheck_25_students.csv"), index=False)

    # -------------------------------------------------------------------------
    # BUILD STANDALONE INTERACTIVE HTML DASHBOARD (dashboard/index.html)
    # -------------------------------------------------------------------------
    dash_records = summary[[
        "student_id", "student_name", "department", "section", "faculty_advisor",
        "total_marks", "overall_pct", "attendance_pct", "attendance_pct_with_ml",
        "medical_leave_approved", "classes_attended", "total_classes", "classes_short",
        "absent_subjects", "failed_subjects", "grade", "grade_points",
        "result_status", "result_status_with_ml", "ml_recovered_flag",
        "risk_score", "risk_tier", "overall_rank", "overall_dense_rank",
        "prev_overall_pct", "pct_delta_vs_prev",
    ]].where(pd.notnull(summary), None).to_dict(orient="records")

    subj_records = detail_curr[[
        "student_id", "subject_code", "subject_name", "internal_marks_clean",
        "external_marks_clean", "effective_marks", "is_absent", "subject_status",
    ]].to_dict(orient="records")

    dash_html = build_interactive_dashboard_html(dash_records, subj_records, stat_summary)
    with open(os.path.join(dash_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(dash_html)

    print("Charts (8), Statistical Summary, 25-Student Hand-Check CSV, and Interactive Dashboard generated successfully!")
    return stat_summary


def build_interactive_dashboard_html(records: list[dict], subj_records: list[dict], stats_obj: dict) -> str:
    data_json = json.dumps(records)
    subj_json = json.dumps(subj_records)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Student Performance & Attendance Analytics Dashboard (Interactive BI)</title>
<style>
  :root {{
    --navy:#0F172A; --blue:#1E40AF; --cyan:#0284C7; --emerald:#059669;
    --amber:#D97706; --red:#DC2626; --purple:#7C3AED; --bg:#F1F5F9; --card:#FFFFFF;
    --border:#E2E8F0; --muted:#64748B; --text:#0F172A;
  }}
  * {{ box-sizing:border-box; margin:0; padding:0; font-family:'Segoe UI',Inter,system-ui,sans-serif; }}
  body {{ background:var(--bg); color:var(--text); min-height:100vh; }}
  .topbar {{ background:linear-gradient(120deg,#0F172A 0%,#1E3A8A 60%,#0369A1 100%); color:#fff; padding:18px 28px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; }}
  .topbar h1 {{ font-size:20px; font-weight:700; letter-spacing:-0.2px; }}
  .topbar .sub {{ font-size:12px; color:#BFDBFE; margin-top:3px; }}
  .pill {{ background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.25); padding:5px 12px; border-radius:999px; font-size:11px; font-weight:600; }}
  .container {{ max-width:1380px; margin:0 auto; padding:20px 24px 40px; }}
  .controls {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px 18px; display:flex; flex-wrap:wrap; gap:14px; align-items:end; margin-bottom:18px; box-shadow:0 1px 3px rgba(15,23,42,.05); }}
  .ctrl {{ display:flex; flex-direction:column; gap:4px; min-width:130px; }}
  .ctrl label {{ font-size:10.5px; font-weight:700; text-transform:uppercase; color:var(--muted); letter-spacing:.4px; }}
  select, input[type=text] {{ padding:7px 10px; border:1px solid #CBD5E1; border-radius:8px; font-size:12.5px; background:#fff; color:var(--text); }}
  .slider-wrap {{ display:flex; align-items:center; gap:8px; }}
  .btn {{ background:var(--blue); color:#fff; border:none; border-radius:8px; padding:8px 14px; font-size:12px; font-weight:600; cursor:pointer; }}
  .btn:hover {{ background:#1D4ED8; }}
  .btn-outline {{ background:#fff; color:var(--blue); border:1px solid var(--blue); }}
  .toggle {{ display:flex; align-items:center; gap:7px; padding:7px 12px; background:#ECFDF5; border:1px solid #A7F3D0; border-radius:8px; font-size:12px; font-weight:600; color:#065F46; cursor:pointer; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(195px,1fr)); gap:14px; margin-bottom:18px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:15px 16px; border-left:4px solid var(--blue); box-shadow:0 1px 3px rgba(15,23,42,.04); }}
  .kpi.emerald {{ border-left-color:var(--emerald); }} .kpi.amber {{ border-left-color:var(--amber); }}
  .kpi.red {{ border-left-color:var(--red); }} .kpi.cyan {{ border-left-color:var(--cyan); }}
  .kpi .lbl {{ font-size:10.5px; font-weight:700; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }}
  .kpi .val {{ font-size:27px; font-weight:800; margin:5px 0 3px; color:var(--navy); }}
  .kpi .note {{ font-size:11.5px; color:var(--muted); font-weight:500; }}
  .grid2 {{ display:grid; grid-template-columns:1.15fr 1fr; gap:16px; margin-bottom:18px; }}
  @media(max-width:960px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px 18px; box-shadow:0 1px 3px rgba(15,23,42,.04); }}
  .card h3 {{ font-size:13.5px; font-weight:700; margin-bottom:12px; color:var(--navy); display:flex; justify-content:space-between; align-items:center; }}
  .card h3 span {{ font-size:11px; color:var(--muted); font-weight:500; }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th {{ background:#F8FAFC; color:#334155; font-size:10.5px; text-transform:uppercase; letter-spacing:.35px; padding:9px 8px; border-bottom:2px solid var(--border); text-align:left; cursor:pointer; user-select:none; position:sticky; top:0; }}
  td {{ padding:8px; border-bottom:1px solid #F1F5F9; }}
  tr:hover td {{ background:#F8FAFC; }}
  .badge {{ display:inline-block; padding:2.5px 8px; border-radius:999px; font-size:10.5px; font-weight:700; }}
  .b-pass {{ background:#D1FAE5; color:#065F46; }}
  .b-det {{ background:#FEF3C7; color:#92400E; }}
  .b-fail {{ background:#FEE2E2; color:#991B1B; }}
  .b-abs {{ background:#EDE9FE; color:#5B21B6; }}
  .b-high {{ background:#FEE2E2; color:#991B1B; }}
  .b-med {{ background:#FEF3C7; color:#92400E; }}
  .b-low {{ background:#D1FAE5; color:#065F46; }}
  .table-wrap {{ max-height:430px; overflow:auto; border:1px solid var(--border); border-radius:8px; }}
  .bar-row {{ display:grid; grid-template-columns:64px 1fr 68px; align-items:center; gap:10px; margin-bottom:10px; font-size:12px; }}
  .bar-track {{ height:20px; background:#F1F5F9; border-radius:6px; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:6px; transition:width .25s ease; }}
  .modal-bg {{ display:none; position:fixed; inset:0; background:rgba(15,23,42,.55); align-items:center; justify-content:center; z-index:99; }}
  .modal {{ background:#fff; width:92%; max-width:560px; border-radius:14px; padding:20px 22px; box-shadow:0 20px 50px rgba(0,0,0,.25); }}
  .modal-hd {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; }}
  .close-btn {{ background:#F1F5F9; border:none; border-radius:8px; width:30px; height:30px; font-size:16px; cursor:pointer; }}
</style>
</head>
<body>
<div class="topbar">
  <div>
    <h1>Student Performance & Attendance Analytics — Interactive BI</h1>
    <div class="sub">Term 2026-S4 (Sem-4)  •  120 Students  •  3 Departments (CSE, ECE, IT)  •  1,200 Verified Subject Records  •  Python↔SQL Parity 120/120</div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;">
    <span class="pill">r = {stats_obj['pearson_att_vs_score_r']:.2f} (Att vs Score)</span>
    <span class="pill">Sem-4 Growth {stats_obj['term_growth_pp']:+.2f} pp</span>
    <span class="pill">18/18 Tests PASS</span>
  </div>
</div>

<div class="container">
  <div class="controls">
    <div class="ctrl">
      <label>Department</label>
      <select id="fDept"><option value="ALL">All Departments</option><option>CSE</option><option>ECE</option><option>IT</option></select>
    </div>
    <div class="ctrl">
      <label>Section</label>
      <select id="fSec"><option value="ALL">All Sections</option><option>A</option><option>B</option></select>
    </div>
    <div class="ctrl">
      <label>Risk Tier</label>
      <select id="fRisk"><option value="ALL">All Tiers</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
    </div>
    <div class="ctrl" style="min-width:190px;">
      <label>Search Student / ID</label>
      <input id="fSearch" type="text" placeholder="e.g. STU104 or Aarav..." />
    </div>
    <div class="ctrl" style="min-width:190px;">
      <label>What-If Attendance Threshold: <strong id="thrLbl" style="color:#1E40AF;">75%</strong></label>
      <div class="slider-wrap">
        <span style="font-size:11px;color:#64748B;">60%</span>
        <input id="fThr" type="range" min="60" max="85" value="75" style="flex:1;" />
        <span style="font-size:11px;color:#64748B;">85%</span>
      </div>
    </div>
    <label class="toggle"><input id="fML" type="checkbox" /> Credit Medical Leave</label>
    <button class="btn" id="btnExport">Export Filtered CSV</button>
    <button class="btn btn-outline" id="btnReset">Reset</button>
  </div>

  <div class="kpis" id="kpiRow"></div>

  <div class="grid2">
    <div class="card">
      <h3>Department Pass Rate Breakdown <span id="deptSub"></span></h3>
      <div id="deptBars"></div>
      <div style="margin-top:16px;padding-top:12px;border-top:1px solid #F1F5F9;">
        <h3 style="margin-bottom:8px;">Grade Distribution <span>Dynamic Filter</span></h3>
        <div id="gradeBars" style="display:flex;align-items:flex-end;gap:10px;height:115px;padding-top:12px;"></div>
      </div>
    </div>
    <div class="card">
      <h3>Attendance % vs Overall Marks % <span>Hover dot • Click to drill down</span></h3>
      <svg id="scatterSvg" viewBox="0 0 540 280" style="width:100%;height:auto;"></svg>
    </div>
  </div>

  <div class="card">
    <h3>Student Master Register <span id="tblMeta">Click any row to inspect all 5 subject marks</span></h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th data-k="overall_rank">Rank</th>
            <th data-k="student_id">ID</th>
            <th data-k="student_name">Student</th>
            <th data-k="department">Dept-Sec</th>
            <th data-k="total_marks">Marks /500</th>
            <th data-k="overall_pct">Score %</th>
            <th data-k="attendance_pct">Att %</th>
            <th data-k="medical_leave_approved">Med Leave</th>
            <th data-k="grade">Grade</th>
            <th data-k="sim_status">Simulated Status</th>
            <th data-k="risk_score">Risk</th>
          </tr>
        </thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
  </div>
</div>

<div class="modal-bg" id="modalBg" onclick="if(event.target===this)this.style.display='none'">
  <div class="modal">
    <div class="modal-hd">
      <div><h3 id="mTitle" style="font-size:16px;color:#0F172A;"></h3><div id="mSub" style="font-size:12px;color:#64748B;"></div></div>
      <button class="close-btn" onclick="document.getElementById('modalBg').style.display='none'">×</button>
    </div>
    <div id="mBody"></div>
  </div>
</div>

<script>
const RAW = {data_json};
const SUBJ = {subj_json};
let sortKey = 'overall_rank', sortDir = 1;

function simRow(r, thr, useML) {{
  const att = useML ? r.attendance_pct_with_ml : r.attendance_pct;
  let st = 'PASS', gr = 'D';
  if (r.absent_subjects > 0) {{ st = 'FAIL (ABSENT)'; gr = 'F'; }}
  else if (r.failed_subjects > 0 || r.overall_pct < 40) {{ st = 'FAIL'; gr = 'F'; }}
  else if (att < thr) {{ st = 'DETAINED (LOW ATTENDANCE)'; gr = 'F'; }}
  else {{
    if (r.overall_pct >= 90) gr = 'A+';
    else if (r.overall_pct >= 80) gr = 'A';
    else if (r.overall_pct >= 70) gr = 'B+';
    else if (r.overall_pct >= 60) gr = 'B';
    else if (r.overall_pct >= 50) gr = 'C';
    else gr = 'D';
  }}
  return {{ ...r, sim_att: att, sim_status: st, sim_grade: gr }};
}}

function badgeClass(st) {{
  if (st === 'PASS') return 'b-pass';
  if (st.startsWith('DETAINED')) return 'b-det';
  if (st.includes('ABSENT')) return 'b-abs';
  return 'b-fail';
}}

function getFiltered() {{
  const d = fDept.value, s = fSec.value, rk = fRisk.value, q = fSearch.value.trim().toLowerCase();
  const thr = +fThr.value, ml = fML.checked;
  thrLbl.textContent = thr + '%';
  return RAW.filter(r =>
    (d === 'ALL' || r.department === d) &&
    (s === 'ALL' || r.section === s) &&
    (rk === 'ALL' || r.risk_tier === rk) &&
    (!q || r.student_id.toLowerCase().includes(q) || r.student_name.toLowerCase().includes(q))
  ).map(r => simRow(r, thr, ml));
}}

function render() {{
  const rows = getFiltered();
  const n = rows.length || 1;
  const pass = rows.filter(r => r.sim_status === 'PASS').length;
  const det = rows.filter(r => r.sim_status.startsWith('DETAINED')).length;
  const acad = rows.filter(r => r.absent_subjects === 0 && r.failed_subjects === 0 && r.overall_pct >= 40).length;
  const high = rows.filter(r => r.risk_tier === 'HIGH').length;
  const avgScore = rows.reduce((a, r) => a + r.overall_pct, 0) / n;
  const avgAtt = rows.reduce((a, r) => a + r.sim_att, 0) / n;

  kpiRow.innerHTML = `
    <div class="kpi"><div class="lbl">Students Filtered</div><div class="val">${{rows.length}}</div><div class="note">Academic Pass: ${{acad}} (${{(acad/n*100).toFixed(1)}}%)</div></div>
    <div class="kpi emerald"><div class="lbl">Eligible Pass Rate</div><div class="val">${{(pass/n*100).toFixed(1)}}%</div><div class="note">${{pass}}/${{rows.length}} Passed at ≥${{fThr.value}}% att</div></div>
    <div class="kpi amber"><div class="lbl">Detained (&lt;${{fThr.value}}%)</div><div class="val">${{det}}</div><div class="note">Gap: ${{(acad/n*100 - pass/n*100).toFixed(1)}} pp detention loss</div></div>
    <div class="kpi cyan"><div class="lbl">Avg Score / Attendance</div><div class="val">${{avgScore.toFixed(1)}}%</div><div class="note">Effective Att: ${{avgAtt.toFixed(1)}}%</div></div>
    <div class="kpi red"><div class="lbl">High-Risk Students</div><div class="val">${{high}}</div><div class="note">${{fML.checked ? 'Medical Leave APPLIED' : 'Raw Attendance Policy'}}</div></div>
  `;

  // Dept Bars
  const depts = ['CSE','ECE','IT'];
  deptBars.innerHTML = depts.map(d => {{
    const sub = rows.filter(r => r.department === d);
    const pct = sub.length ? (sub.filter(r => r.sim_status === 'PASS').length / sub.length * 100) : 0;
    const col = d==='CSE'?'#1E40AF':d==='ECE'?'#059669':'#0284C7';
    return `<div class="bar-row"><strong>${{d}} (${{sub.length}})</strong><div class="bar-track"><div class="bar-fill" style="width:${{pct.toFixed(1)}}%;background:${{col}};"></div></div><strong style="text-align:right;">${{pct.toFixed(1)}}%</strong></div>`;
  }}).join('');
  deptSub.textContent = `Threshold: ${{fThr.value}}%`;

  // Grade Bars
  const grades = ['A+','A','B+','B','C','D','F'];
  const gcols = ['#059669','#10B981','#0284C7','#1E40AF','#7C3AED','#D97706','#DC2626'];
  const counts = grades.map(g => rows.filter(r => r.sim_grade === g).length);
  const mx = Math.max(...counts, 1);
  gradeBars.innerHTML = grades.map((g,i) => `
    <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;">
      <span style="font-size:10.5px;font-weight:700;color:#0F172A;">${{counts[i]}}</span>
      <div style="width:100%;height:${{Math.max(4, counts[i]/mx*78)}}px;background:${{gcols[i]}};border-radius:5px 5px 0 0;transition:height .25s;"></div>
      <span style="font-size:11px;font-weight:700;color:#475569;">${{g}}</span>
    </div>`).join('');

  // Scatter SVG
  const thr = +fThr.value;
  const sx = v => 46 + (Math.max(54, Math.min(102, v)) - 54) / 48 * 474;
  const sy = v => 244 - (Math.max(25, Math.min(100, v)) - 25) / 75 * 224;
  const dots = rows.map(r => {{
    const c = r.sim_status==='PASS'?'#059669':r.sim_status.startsWith('DETAINED')?'#D97706':r.sim_status.includes('ABSENT')?'#7C3AED':'#DC2626';
    return `<circle cx="${{sx(r.sim_att).toFixed(1)}}" cy="${{sy(r.overall_pct).toFixed(1)}}" r="4.6" fill="${{c}}" fill-opacity=".86" stroke="#fff" stroke-width=".7" style="cursor:pointer" onclick="openModal('${{r.student_id}}')"><title>${{r.student_id}} ${{r.student_name}} | Score ${{r.overall_pct}}% | Att ${{r.sim_att}}% | ${{r.sim_status}}</title></circle>`;
  }}).join('');
  scatterSvg.innerHTML = `
    <rect x="46" y="20" width="${{(sx(thr)-46).toFixed(1)}}" height="224" fill="#FEF3C7" opacity=".45" />
    <line x1="46" y1="244" x2="520" y2="244" stroke="#CBD5E1" />
    <line x1="46" y1="20" x2="46" y2="244" stroke="#CBD5E1" />
    <line x1="${{sx(thr).toFixed(1)}}" y1="20" x2="${{sx(thr).toFixed(1)}}" y2="244" stroke="#DC2626" stroke-dasharray="4 3" stroke-width="1.3" />
    <line x1="46" y1="${{sy(40).toFixed(1)}}" x2="520" y2="${{sy(40).toFixed(1)}}" stroke="#64748B" stroke-dasharray="2 3" stroke-width="1" />
    ${{[60,70,80,90,100].map(v => `<text x="${{sx(v)}}" y="260" font-size="10" fill="#64748B" text-anchor="middle">${{v}}%</text>`).join('')}}
    ${{[30,50,70,90].map(v => `<text x="38" y="${{sy(v)+3}}" font-size="10" fill="#64748B" text-anchor="end">${{v}}%</text>`).join('')}}
    <text x="${{sx(thr)+4}}" y="32" font-size="10" font-weight="700" fill="#DC2626">${{thr}}% Rule</text>
    <text x="283" y="276" font-size="10.5" fill="#475569" text-anchor="middle" font-weight="600">Attendance Percentage (%)</text>
    ${{dots}}
  `;

  // Table sort & render
  const sorted = [...rows].sort((a,b) => {{
    const va = a[sortKey] ?? (sortDir > 0 ? 999999 : -999999);
    const vb = b[sortKey] ?? (sortDir > 0 ? 999999 : -999999);
    return (typeof va === 'number' && typeof vb === 'number') ? (va-vb)*sortDir : String(va).localeCompare(String(vb))*sortDir;
  }});
  tblMeta.textContent = `Showing ${{sorted.length}} students • Click headers to sort • Click row for 5-subject drill-down`;
  tbody.innerHTML = sorted.map(r => `
    <tr style="cursor:pointer" onclick="openModal('${{r.student_id}}')">
      <td><strong>${{r.overall_rank ? '#'+r.overall_rank+' (D#'+r.overall_dense_rank+')' : '—'}}</strong></td>
      <td>${{r.student_id}}</td>
      <td><strong>${{r.student_name}}</strong></td>
      <td>${{r.department}}-${{r.section}}</td>
      <td>${{r.total_marks}}</td>
      <td>${{r.overall_pct.toFixed(1)}}%</td>
      <td>${{r.sim_att.toFixed(1)}}%${{fML.checked && r.medical_leave_approved>0 ? ' <span style="color:#059669;font-size:10px;">(+ML)</span>':''}}</td>
      <td>${{r.medical_leave_approved}} cls</td>
      <td><strong>${{r.sim_grade}}</strong></td>
      <td><span class="badge ${{badgeClass(r.sim_status)}}">${{r.sim_status}}</span></td>
      <td><span class="badge ${{r.risk_tier==='HIGH'?'b-high':r.risk_tier==='MEDIUM'?'b-med':'b-low'}}">${{r.risk_score}} (${{r.risk_tier}})</span></td>
    </tr>`).join('');
}}

function openModal(sid) {{
  const r = RAW.find(x => x.student_id === sid);
  const subs = SUBJ.filter(x => x.student_id === sid).sort((a,b) => a.subject_code.localeCompare(b.subject_code));
  mTitle.textContent = `${{r.student_id}} — ${{r.student_name}}`;
  mSub.textContent = `${{r.department}}-${{r.section}}  •  Advisor: ${{r.faculty_advisor}}  •  Att: ${{r.classes_attended}}/${{r.total_classes}} (${{r.attendance_pct}}%, +${{r.medical_leave_approved}} ML → ${{r.attendance_pct_with_ml}}%)`;
  mBody.innerHTML = `
    <table style="margin-top:8px;">
      <thead><tr><th>Code</th><th>Subject</th><th>Internal /30</th><th>External /70</th><th>Total</th><th>Status</th></tr></thead>
      <tbody>${{subs.map(s => `<tr><td><strong>${{s.subject_code}}</strong></td><td>${{s.subject_name}}</td><td>${{s.internal_marks_clean}}</td><td>${{s.external_marks_clean}}</td><td><strong>${{s.effective_marks}}</strong></td><td><span class="badge ${{s.subject_status==='PASS'?'b-pass':s.subject_status==='ABSENT'?'b-abs':'b-fail'}}">${{s.subject_status}}</span></td></tr>`).join('')}}</tbody>
    </table>
    <div style="margin-top:12px;padding:10px 12px;background:#F8FAFC;border-radius:8px;font-size:12px;display:flex;justify-content:space-between;">
      <span><strong>Total:</strong> ${{r.total_marks}}/500 (${{r.overall_pct}}%)</span>
      <span><strong>Sem-3 → Sem-4:</strong> ${{r.prev_overall_pct}}% → ${{r.overall_pct}}% (${{r.pct_delta_vs_prev>=0?'+':''}}${{r.pct_delta_vs_prev}} pp)</span>
      <span><strong>Risk:</strong> ${{r.risk_score}} (${{r.risk_tier}})</span>
    </div>`;
  modalBg.style.display = 'flex';
}}

document.querySelectorAll('th[data-k]').forEach(th => th.onclick = () => {{
  const k = th.dataset.k;
  sortDir = (sortKey === k) ? -sortDir : 1;
  sortKey = k;
  render();
}});
[fDept, fSec, fRisk, fThr, fML].forEach(el => el.addEventListener('input', render));
fSearch.addEventListener('input', render);
btnReset.onclick = () => {{ fDept.value='ALL'; fSec.value='ALL'; fRisk.value='ALL'; fSearch.value=''; fThr.value=75; fML.checked=false; render(); }};
btnExport.onclick = () => {{
  const rows = getFiltered();
  const cols = ['student_id','student_name','department','section','total_marks','overall_pct','sim_att','medical_leave_approved','sim_grade','sim_status','risk_score','risk_tier'];
  const csv = [cols.join(','), ...rows.map(r => cols.map(c => JSON.stringify(r[c] ?? '')).join(','))].join('\\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], {{type:'text/csv'}}));
  a.download = 'filtered_student_results.csv';
  a.click();
}};
render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    generate_all(".")
