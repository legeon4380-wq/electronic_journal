from __future__ import annotations

import io
from datetime import date
from typing import Optional

import pandas as pd

from modules import analytics, auth
from storage import database as db
from storage.database import AccessDeniedError, ValidationError


def load_group_records(
    group_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    semester: Optional[int] = None,
    actor: Optional[dict] = None,
    include_archived: bool = False,
) -> pd.DataFrame:
    sql = """
        SELECT s.id AS student_id,
               s.full_name,
               COALESCE(lg.name, g.name) AS group_name,
               sub.name AS subject_name,
               l.id AS lesson_id,
               l.lesson_date,
               l.topic,
               wt.name AS work_type_name,
               wt.weight,
               r.grade,
               r.attendance
        FROM students s
        JOIN groups g ON g.id = s.group_id
        LEFT JOIN records r ON r.student_id = s.id
        LEFT JOIN lessons l ON l.id = r.lesson_id
        LEFT JOIN groups lg ON lg.id = l.group_id
        LEFT JOIN subjects sub ON sub.id = l.subject_id
        LEFT JOIN work_types wt ON wt.id = l.work_type_id
        WHERE 1=1
    """
    params: list = []
    if not include_archived:
        sql += " AND s.is_archived = FALSE"
    if actor is not None:
        if actor.get("role") == "student":
            if not actor.get("student_id"):
                raise AccessDeniedError("Учётная запись не привязана к студенту")
            if subject_id is not None:
                auth.require_subject_access(actor, subject_id, edit=False)
            sql += " AND s.id = %s"
            params.append(actor["student_id"])
        elif actor.get("role") == "teacher":
            if subject_id is not None:
                auth.require_subject_access(actor, subject_id, edit=False)
            sql += " AND sub.teacher_user_id = %s"
            params.append(actor["id"])
        elif actor.get("role") != "admin":
            raise AccessDeniedError("Недостаточно прав")
    if group_id is not None:
        sql += " AND s.group_id = %s"
        params.append(group_id)
    if subject_id is not None:
        sql += " AND l.subject_id = %s"
        params.append(subject_id)
    if semester is not None:
        sql += " AND sub.semester = %s"
        params.append(semester)
    sql += " ORDER BY g.name, s.full_name, l.lesson_date, l.id"
    rows = db.fetch_all(sql, params)
    columns = [
        "student_id", "full_name", "group_name", "subject_name",
        "lesson_id", "lesson_date", "topic", "work_type_name",
        "weight", "grade", "attendance",
    ]
    return pd.DataFrame(rows, columns=columns)

def build_summary(
    group_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    semester: Optional[int] = None,
    actor: Optional[dict] = None,
) -> pd.DataFrame:
    return analytics.compute_summary(
        load_group_records(group_id, subject_id, semester, actor=actor)
    )


def _to_csv_bytes(df: pd.DataFrame, column_map: Optional[dict] = None) -> bytes:
    if df is None or df.empty:
        raise ValidationError("Нет данных для экспорта")
    out = df.copy()
    if column_map:
        out = out.rename(columns=column_map)
    buffer = io.BytesIO()
    out.to_csv(buffer, index=False, encoding="utf-8-sig")
    return buffer.getvalue()


def _to_xlsx_bytes(df: pd.DataFrame, column_map: Optional[dict] = None) -> bytes:
    if df is None or df.empty:
        raise ValidationError("Нет данных для экспорта")
    out = df.copy()
    if column_map:
        out = out.rename(columns=column_map)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        out.to_excel(writer, index=False, sheet_name="Данные")
    return buffer.getvalue()


def export_summary_csv(
    group_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    semester: Optional[int] = None,
    actor: Optional[dict] = None,
) -> bytes:
    if actor is not None:
        if actor.get("role") == "student":
            auth.require_permission(actor, "export_own")
        elif actor.get("role") == "teacher":
            auth.require_permission(actor, "export_subjects")
        else:
            auth.require_permission(actor, "export_all")
    summary = build_summary(group_id, subject_id, semester, actor=actor)
    if summary.empty:
        raise ValidationError("Нет данных для экспорта: в выборке отсутствуют студенты")
    return _to_csv_bytes(
        summary.drop(columns=["student_id"]),
        {
            "full_name": "ФИО",
            "avg_grade": "Средний балл",
            "weighted_avg": "Взвешенный балл",
            "attendance_pct": "Посещаемость, %",
            "final_grade": "Итог",
        },
    )


def export_students(df: pd.DataFrame, fmt: str = "csv", actor: Optional[dict] = None) -> bytes:
    if actor is not None:
        auth.require_permission(actor, "export_all")
    if df is None or df.empty:
        raise ValidationError("Нет данных для экспорта: список студентов пуст")
    out = df.drop(columns=[c for c in ("id", "group_id", "user_id") if c in df.columns])
    mapping = {
        "full_name": "ФИО",
        "student_card_num": "Номер зачётки",
        "group_name": "Группа",
        "course": "Курс",
        "admission_year": "Год поступления",
    }
    if fmt == "xlsx":
        return _to_xlsx_bytes(out, mapping)
    return _to_csv_bytes(out, mapping)


def export_records(df: pd.DataFrame, fmt: str = "csv", actor: Optional[dict] = None) -> bytes:
    if actor is not None:
        if actor.get("role") == "student":
            auth.require_permission(actor, "export_own")
        elif actor.get("role") == "teacher":
            auth.require_permission(actor, "export_subjects")
        else:
            auth.require_permission(actor, "export_all")
    if df is None or df.empty:
        raise ValidationError("Нет данных для экспорта: записи не найдены")
    out = df.drop(columns=[c for c in ("id", "student_id", "subject_id") if c in df.columns])
    mapping = {
        "student_name": "Студент",
        "student_card_num": "Номер зачётки",
        "group_name": "Группа",
        "subject_name": "Дисциплина",
        "lesson_date": "Дата занятия",
        "topic": "Тема",
        "work_type_name": "Тип работы",
        "weight": "Вес",
        "grade": "Оценка",
        "attendance": "Посещаемость",
    }
    if fmt == "xlsx":
        return _to_xlsx_bytes(out, mapping)
    return _to_csv_bytes(out, mapping)


def export_analytics_report(
    records_df: pd.DataFrame,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    by: Optional[str] = None,
    fmt: str = "csv",
    actor: Optional[dict] = None,
) -> bytes:
    if actor is not None:
        if actor.get("role") == "student":
            auth.require_permission(actor, "export_own")
        elif actor.get("role") == "teacher":
            auth.require_permission(actor, "export_subjects")
        else:
            auth.require_permission(actor, "export_all")
    kpi = analytics.compute_kpi(records_df, date_from, date_to)
    kpi_df = pd.DataFrame([{"Показатель": k, "Значение": v} for k, v in kpi.items()])
    groups_df = analytics.group_summary(records_df, by) if by else pd.DataFrame()
    if fmt == "xlsx":
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            kpi_df.to_excel(writer, index=False, sheet_name="Показатели")
            if not groups_df.empty:
                groups_df.to_excel(writer, index=False, sheet_name="Группировка")
        return buffer.getvalue()
    parts = ["ПОКАЗАТЕЛИ", kpi_df.to_csv(index=False, sep=";")]
    if not groups_df.empty:
        parts.append("\nГРУППИРОВКА")
        parts.append(groups_df.to_csv(index=False, sep=";"))
    buffer = io.BytesIO()
    buffer.write("\n".join(parts).encode("utf-8-sig"))
    return buffer.getvalue()


def export_action_log(df: pd.DataFrame, fmt: str = "csv", actor: Optional[dict] = None) -> bytes:
    if actor is not None:
        auth.require_permission(actor, "view_action_log")
    if df is None or df.empty:
        raise ValidationError("Журнал действий пуст")
    out = df.copy()
    mapping = {
        "created_at": "Дата и время",
        "action_type": "Действие",
        "object_type": "Объект",
        "object_id": "ID объекта",
        "result": "Результат",
        "username": "Пользователь",
        "user_id": "ID пользователя",
        "old_values": "Было",
        "new_values": "Стало",
    }
    out = out.drop(columns=[c for c in ("id",) if c in out.columns])
    if fmt == "xlsx":
        return _to_xlsx_bytes(out, mapping)
    return _to_csv_bytes(out, mapping)


def build_student_chart(
    group_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    semester: Optional[int] = None,
    actor: Optional[dict] = None,
):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    summary = build_summary(group_id, subject_id, semester, actor=actor)
    fig, ax = plt.subplots(figsize=(7, 3))
    if summary.empty:
        ax.set_title("Нет данных для построения графика")
        ax.axis("off")
    else:
        values = summary["weighted_avg"].fillna(0)
        positions = range(len(summary))
        ax.bar(positions, values, color="#4c72b0")
        ax.set_xticks(list(positions))
        ax.set_xticklabels(summary["full_name"], rotation=30, ha="right", fontsize=8)
        ax.set_ylim(0, 5)
        ax.set_ylabel("Взвешенный балл")
        ax.set_title("Успеваемость студентов")
    fig.tight_layout()
    return fig


def build_subject_chart(records_df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 3))
    if records_df is None or records_df.empty or "subject_name" not in records_df.columns:
        ax.set_title("Нет данных по дисциплинам")
        ax.axis("off")
        fig.tight_layout()
        return fig
    graded = records_df.dropna(subset=["grade", "subject_name"])
    if graded.empty:
        ax.set_title("Нет оценок по дисциплинам")
        ax.axis("off")
        fig.tight_layout()
        return fig
    grouped = graded.groupby("subject_name")["grade"].mean().sort_index()
    names = list(grouped.index)
    values = [float(v) for v in grouped.values]
    positions = range(len(names))
    ax.bar(positions, values, color="#55a868")
    ax.set_xticks(list(positions))
    ax.set_xticklabels(names, rotation=20, ha="right", fontsize=9)
    ax.set_ylim(0, 5)
    ax.set_ylabel("Средний балл")
    ax.set_title("Средний балл по дисциплинам")
    fig.tight_layout()
    return fig


def build_distribution_chart(records_df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    distribution = analytics.compute_distribution(records_df)
    fig, ax = plt.subplots(figsize=(5, 3))
    labels = [str(k) for k in distribution.keys()]
    values = list(distribution.values())
    if sum(values) == 0:
        ax.set_title("Оценок нет")
        ax.axis("off")
    else:
        ax.bar(labels, values, color="#c44e52")
        ax.set_xlabel("Оценка")
        ax.set_ylabel("Количество")
        ax.set_title("Распределение оценок")
    fig.tight_layout()
    return fig


def build_trend_chart(records_df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 3))
    if records_df is None or records_df.empty or "lesson_date" not in records_df.columns:
        ax.set_title("Нет данных для тренда")
        ax.axis("off")
        fig.tight_layout()
        return fig
    graded = records_df.dropna(subset=["grade"]).copy()
    if graded.empty:
        ax.set_title("Нет оценок за период")
        ax.axis("off")
        fig.tight_layout()
        return fig
    graded["lesson_date"] = pd.to_datetime(graded["lesson_date"], errors="coerce")
    graded = graded.dropna(subset=["lesson_date"])
    grouped = graded.groupby("lesson_date")["grade"].mean().sort_index()
    ax.plot(grouped.index, grouped.values, marker="o", color="#8172b2")
    ax.set_ylim(0, 5)
    ax.set_ylabel("Средний балл")
    ax.set_title("Динамика среднего балла")
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


def build_attendance_chart(records_df: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5, 3))
    if records_df is None or records_df.empty or "attendance" not in records_df.columns:
        ax.set_title("Нет данных")
        ax.axis("off")
        fig.tight_layout()
        return fig
    att = records_df["attendance"].dropna()
    if att.empty:
        ax.set_title("Нет отмеченной посещаемости")
        ax.axis("off")
    else:
        counts = att.value_counts()
        ax.pie(counts.values, labels=counts.index, autopct="%1.1f%%")
        ax.set_title("Посещаемость")
    fig.tight_layout()
    return fig