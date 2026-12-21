from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

import pandas as pd

from storage import database as db

MIN_PASS_WEIGHTED = Decimal("3.00")
MIN_ATTENDANCE_PCT = Decimal("60")
PRESENT_STATUS = "П"
Q2 = Decimal("0.01")
Q1 = Decimal("1")


def _r2(value: Decimal) -> Decimal:
    return value.quantize(Q2, rounding=ROUND_HALF_UP)


def _final_status(weighted: Optional[Decimal], attendance: Optional[Decimal]):
    if weighted is None:
        return None
    if weighted < MIN_PASS_WEIGHTED:
        return "Недоп."
    if attendance is not None and attendance < MIN_ATTENDANCE_PCT:
        return "Недоп."
    return max(2, min(5, int(weighted.quantize(Q1, rounding=ROUND_HALF_UP))))


def compute_summary(records_df: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "student_id",
        "full_name",
        "avg_grade",
        "weighted_avg",
        "attendance_pct",
        "final_grade",
    ]
    if records_df is None or records_df.empty:
        return pd.DataFrame(columns=columns)
    result = []
    for (student_id, full_name), group in records_df.groupby(
        ["student_id", "full_name"], sort=False
    ):
        grades = group["grade"].dropna()
        avg = None if grades.empty else _r2(Decimal(str(grades.mean())))

        graded = group[group["grade"].notna()]
        if graded.empty:
            weighted = None
        else:
            weights = graded["weight"].astype(float)
            den = Decimal(str(weights.sum()))
            if den == 0:
                weighted = None
            else:
                num = Decimal(str((graded["grade"].astype(float) * weights).sum()))
                weighted = _r2(num / den)

        att_series = group["attendance"].dropna()
        if att_series.empty:
            attendance = None
        else:
            present = int((att_series == PRESENT_STATUS).sum())
            attendance = _r2(Decimal(present) * Decimal(100) / Decimal(len(att_series)))

        result.append(
            {
                "student_id": int(student_id),
                "full_name": str(full_name),
                "avg_grade": None if avg is None else float(avg),
                "weighted_avg": None if weighted is None else float(weighted),
                "attendance_pct": None if attendance is None else float(attendance),
                "final_grade": _final_status(weighted, attendance),
            }
        )
    return pd.DataFrame(result, columns=columns)


def compute_distribution(records_df: pd.DataFrame) -> dict[int, int]:
    result = {2: 0, 3: 0, 4: 0, 5: 0}
    if records_df is None or records_df.empty:
        return result
    for value in records_df["grade"].dropna().astype(int):
        if value in result:
            result[value] += 1
    return result


def filter_by_period(
    records_df: pd.DataFrame,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> pd.DataFrame:
    if records_df is None or records_df.empty:
        return records_df
    df = records_df.copy()
    if "lesson_date" not in df.columns:
        return df
    if date_from is None and date_to is None:
        return df
    dates = pd.to_datetime(df["lesson_date"], errors="coerce")
    mask = dates.notna()
    if date_from is not None:
        mask &= dates >= pd.Timestamp(date_from)
    if date_to is not None:
        mask &= dates <= pd.Timestamp(date_to)
    return df[mask]


def compute_kpi(
    records_df: pd.DataFrame,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> dict:
    empty = {
        "students_count": 0,
        "groups_count": 0,
        "subjects_count": 0,
        "lessons_count": 0,
        "grades_count": 0,
        "avg_grade": None,
        "weighted_avg": None,
        "attendance_pct": None,
        "excellent_count": 0,
        "at_risk_count": 0,
    }
    df = filter_by_period(records_df, date_from, date_to)
    if df is None or df.empty:
        return empty
    summary = compute_summary(df)
    graded = df["grade"].dropna()
    avg_grade = None if graded.empty else round(float(graded.mean()), 2)
    weighted_series = summary["weighted_avg"].dropna()
    weighted_avg = None if weighted_series.empty else round(float(weighted_series.mean()), 2)
    attendance_series = summary["attendance_pct"].dropna()
    attendance_pct = None if attendance_series.empty else round(float(attendance_series.mean()), 2)
    excellent = int((summary["weighted_avg"].fillna(0) >= 4.5).sum())
    at_risk = int((summary["final_grade"] == "Недоп.").sum())
    groups_count = df["group_name"].nunique() if "group_name" in df.columns else 0
    subjects_count = df["subject_name"].nunique() if "subject_name" in df.columns else 0
    return {
        "students_count": int(df["student_id"].nunique()),
        "groups_count": int(groups_count),
        "subjects_count": int(subjects_count),
        "lessons_count": int(df["lesson_id"].nunique()) if "lesson_id" in df.columns else 0,
        "grades_count": int(len(graded)),
        "avg_grade": avg_grade,
        "weighted_avg": weighted_avg,
        "attendance_pct": attendance_pct,
        "excellent_count": excellent,
        "at_risk_count": at_risk,
    }


def group_summary(records_df: pd.DataFrame, by: str) -> pd.DataFrame:
    if records_df is None or records_df.empty or by not in records_df.columns:
        return pd.DataFrame()
    rows = []
    for key, group in records_df.groupby(by, dropna=False):
        summary = compute_summary(group)
        graded = group["grade"].dropna()
        weighted_series = summary["weighted_avg"].dropna()
        attendance_series = summary["attendance_pct"].dropna()
        rows.append(
            {
                by: key,
                "students_count": int(group["student_id"].nunique()),
                "grades_count": int(len(graded)),
                "avg_grade": None if graded.empty else round(float(graded.mean()), 2),
                "weighted_avg": None if weighted_series.empty else round(float(weighted_series.mean()), 2),
                "attendance_pct": None if attendance_series.empty else round(float(attendance_series.mean()), 2),
                "at_risk": int((summary["final_grade"] == "Недоп.").sum()),
            }
        )
    return pd.DataFrame(rows).sort_values(by="weighted_avg", ascending=False, na_position="last")


def check_student_at_risk(student_id: int, group_id: int, subject_id: int) -> tuple[bool, str]:
    rows = db.fetch_all(
        """
        SELECT s.id AS student_id, s.full_name, wt.weight,
               r.grade, r.attendance
        FROM students s
        JOIN records r ON r.student_id = s.id
        JOIN lessons l ON l.id = r.lesson_id AND l.subject_id = %s
        JOIN work_types wt ON wt.id = l.work_type_id
        WHERE s.id = %s
        """,
        (subject_id, student_id),
    )
    if not rows:
        return False, ""
    df = pd.DataFrame(rows)
    summary = compute_summary(df)
    if summary.empty:
        return False, ""
    row = summary.iloc[0]
    reasons = []
    if row["weighted_avg"] is not None and row["weighted_avg"] < 3.0:
        reasons.append(f"взвешенный балл {row['weighted_avg']:.2f} < 3.00")
    if row["attendance_pct"] is not None and row["attendance_pct"] < 60.0:
        reasons.append(f"посещаемость {row['attendance_pct']:.2f}% < 60%")
    if reasons:
        return True, "; ".join(reasons)
    return False, ""