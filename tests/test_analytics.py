import pandas as pd
import pytest

from modules import analytics


def make_df(rows):
    return pd.DataFrame(
        rows,
        columns=["student_id", "full_name", "lesson_id", "lesson_date", "group_name", "subject_name", "work_type_name", "grade", "attendance", "weight"],
    )


def test_weighted_uses_only_graded():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 5.0, "П", 2.0],
        [1, "Иванов", 2, "2026-09-02", "ИСП-21", "БД", "Лекция", 4.0, "П", 1.0],
        [1, "Иванов", 3, "2026-09-03", "ИСП-21", "БД", "Лекция", None, "П", 3.0],
    ])
    row = analytics.compute_summary(df).iloc[0]
    assert row["weighted_avg"] == pytest.approx(4.67)
    assert row["avg_grade"] == pytest.approx(4.5)
    assert row["attendance_pct"] == pytest.approx(100.0)
    assert row["final_grade"] == 5


def test_empty_grades_protect_division():
    df = make_df([[1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", None, "Н", 1.0]])
    row = analytics.compute_summary(df).iloc[0]
    assert row["weighted_avg"] is None
    assert row["avg_grade"] is None
    assert row["final_grade"] is None


def test_low_attendance_gives_nedop():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 4.0, "Н", 1.0],
        [1, "Иванов", 2, "2026-09-02", "ИСП-21", "БД", "Лекция", 5.0, "Н", 1.0],
        [1, "Иванов", 3, "2026-09-03", "ИСП-21", "БД", "Лекция", 5.0, "П", 1.0],
    ])
    row = analytics.compute_summary(df).iloc[0]
    assert row["attendance_pct"] == pytest.approx(33.33)
    assert row["final_grade"] == "Недоп."


def test_low_weighted_gives_nedop():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 2.0, "П", 1.0],
        [1, "Иванов", 2, "2026-09-02", "ИСП-21", "БД", "Лекция", 3.0, "П", 1.0],
    ])
    row = analytics.compute_summary(df).iloc[0]
    assert row["weighted_avg"] == pytest.approx(2.5)
    assert row["final_grade"] == "Недоп."


def test_round_half_up_boundary():
    df = make_df([[1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 4.5, "П", 1.0]])
    row = analytics.compute_summary(df).iloc[0]
    assert row["final_grade"] == 5


def test_empty_dataframe_returns_columns():
    result = analytics.compute_summary(pd.DataFrame())
    assert list(result.columns) == ["student_id", "full_name", "avg_grade", "weighted_avg", "attendance_pct", "final_grade"]


def test_kpi_empty():
    kpi = analytics.compute_kpi(pd.DataFrame())
    assert kpi["students_count"] == 0
    assert kpi["avg_grade"] is None


def test_kpi_period_filter():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 5.0, "П", 1.0],
        [1, "Иванов", 2, "2026-12-01", "ИСП-21", "БД", "Лекция", 2.0, "П", 1.0],
    ])
    from datetime import date
    kpi_all = analytics.compute_kpi(df)
    kpi_sep = analytics.compute_kpi(df, date(2026, 9, 1), date(2026, 9, 30))
    assert kpi_all["grades_count"] == 2
    assert kpi_sep["grades_count"] == 1
    assert kpi_sep["avg_grade"] == pytest.approx(5.0)


def test_group_summary_by_subject():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 5.0, "П", 1.0],
        [1, "Иванов", 2, "2026-09-02", "ИСП-21", "Программирование", "Лекция", 3.0, "П", 1.0],
    ])
    grouped = analytics.group_summary(df, "subject_name")
    assert len(grouped) == 2
    subjects = set(grouped["subject_name"])
    assert subjects == {"БД", "Программирование"}


def test_distribution_counts():
    df = make_df([
        [1, "Иванов", 1, "2026-09-01", "ИСП-21", "БД", "Лекция", 5.0, "П", 1.0],
        [1, "Иванов", 2, "2026-09-02", "ИСП-21", "БД", "Лекция", 5.0, "П", 1.0],
        [1, "Иванов", 3, "2026-09-03", "ИСП-21", "БД", "Лекция", 2.0, "П", 1.0],
    ])
    dist = analytics.compute_distribution(df)
    assert dist == {2: 1, 3: 0, 4: 0, 5: 2}