from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd

from modules import auth
from storage import database as db
from storage.database import AccessDeniedError

STUDENT_SORT_FIELDS = {
    "ФИО": "full_name",
    "Номер зачётки": "student_card_num",
    "Группа": "group_name",
    "Курс": "course",
    "Год поступления": "admission_year",
}

RECORD_SORT_FIELDS = {
    "Дата занятия": "lesson_date",
    "Студент": "student_name",
    "Дисциплина": "subject_name",
    "Группа": "group_name",
    "Тип работы": "work_type_name",
    "Оценка": "grade",
}


def search_students(
    search: Optional[str] = None,
    group_id: Optional[int] = None,
    course: Optional[int] = None,
    admission_year: Optional[int] = None,
    sort_by: str = "full_name",
    descending: bool = False,
    actor: Optional[dict] = None,
    state: str = "active",
) -> pd.DataFrame:
    if actor is not None:
        if actor.get("role") == "student":
            raise AccessDeniedError("Студенту запрещён поиск по списку студентов")
        if actor.get("role") not in ("admin", "teacher"):
            raise AccessDeniedError("Недостаточно прав для поиска студентов")

    sql = """
        SELECT s.id, s.full_name, s.student_card_num,
               s.group_id, g.name AS group_name, g.course, g.admission_year,
               s.is_archived, s.archived_at
        FROM students s
        JOIN groups g ON g.id = s.group_id
        WHERE 1=1
    """
    params: list = []

    if actor is not None and actor.get("role") == "teacher":
        sql += (
            " AND EXISTS ("
            "SELECT 1 FROM lessons l "
            "JOIN subjects sub ON sub.id = l.subject_id "
            "WHERE l.group_id = s.group_id AND sub.teacher_user_id = %s)"
        )
        params.append(actor["id"])

    if state == "active":
        sql += " AND s.is_archived = FALSE"
    elif state == "archived":
        sql += " AND s.is_archived = TRUE"

    if search:
        pattern = f"%{search.strip()}%"
        sql += " AND (s.full_name ILIKE %s OR s.student_card_num ILIKE %s OR g.name ILIKE %s)"
        params.extend([pattern, pattern, pattern])
    if group_id:
        sql += " AND s.group_id = %s"
        params.append(group_id)
    if course:
        sql += " AND g.course = %s"
        params.append(course)
    if admission_year:
        sql += " AND g.admission_year = %s"
        params.append(admission_year)

    rows = db.fetch_all(sql, params)
    df = pd.DataFrame(
        rows,
        columns=[
            "id", "full_name", "student_card_num", "group_id",
            "group_name", "course", "admission_year",
            "is_archived", "archived_at",
        ],
    )
    if df.empty:
        return df
    if sort_by in df.columns:
        df = df.sort_values(by=sort_by, ascending=not descending, na_position="last")
    return df.reset_index(drop=True)


def search_records(
    search: Optional[str] = None,
    group_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    work_type_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    grade_min: Optional[int] = None,
    grade_max: Optional[int] = None,
    attendance: Optional[str] = None,
    sort_by: str = "lesson_date",
    descending: bool = False,
    actor: Optional[dict] = None,
) -> pd.DataFrame:
    sql = """
        SELECT r.id, r.student_id, s.full_name AS student_name, s.student_card_num,
               lg.name AS group_name, sub.name AS subject_name, l.subject_id,
               l.lesson_date, l.topic, wt.name AS work_type_name, wt.weight,
               r.grade, r.attendance
        FROM records r
        JOIN lessons l ON l.id = r.lesson_id
        JOIN groups lg ON lg.id = l.group_id
        JOIN students s ON s.id = r.student_id
        JOIN subjects sub ON sub.id = l.subject_id
        JOIN work_types wt ON wt.id = l.work_type_id
        WHERE 1=1
    """
    params: list = []

    if actor is not None:
        if actor.get("role") == "student":
            if not actor.get("student_id"):
                raise AccessDeniedError("Учётная запись не привязана к студенту")
            if subject_id is not None and not auth.can_access_subject(actor, subject_id, edit=False):
                raise AccessDeniedError("Нет доступа к дисциплине")
            sql += " AND r.student_id = %s"
            params.append(actor["student_id"])
        elif actor.get("role") == "teacher":
            if subject_id is not None:
                auth.require_subject_access(actor, subject_id, edit=False)
            sql += " AND sub.teacher_user_id = %s"
            params.append(actor["id"])
        elif actor.get("role") != "admin":
            raise AccessDeniedError("Недостаточно прав для поиска записей")

    if search:
        pattern = f"%{search.strip()}%"
        sql += " AND (s.full_name ILIKE %s OR sub.name ILIKE %s OR COALESCE(l.topic,'') ILIKE %s)"
        params.extend([pattern, pattern, pattern])

    if group_id:
        sql += " AND l.group_id = %s"
        params.append(group_id)
    if subject_id:
        sql += " AND l.subject_id = %s"
        params.append(subject_id)
    if work_type_id:
        sql += " AND l.work_type_id = %s"
        params.append(work_type_id)
    if date_from:
        sql += " AND l.lesson_date >= %s"
        params.append(date_from)
    if date_to:
        sql += " AND l.lesson_date <= %s"
        params.append(date_to)
    if grade_min is not None:
        sql += " AND r.grade >= %s"
        params.append(grade_min)
    if grade_max is not None:
        sql += " AND r.grade <= %s"
        params.append(grade_max)
    if attendance:
        sql += " AND r.attendance = %s"
        params.append(attendance)

    rows = db.fetch_all(sql, params)
    df = pd.DataFrame(
        rows,
        columns=[
            "id",
            "student_id",
            "student_name",
            "student_card_num",
            "group_name",
            "subject_name",
            "subject_id",
            "lesson_date",
            "topic",
            "work_type_name",
            "weight",
            "grade",
            "attendance",
        ],
    )
    if df.empty:
        return df
    if sort_by in df.columns:
        df = df.sort_values(by=sort_by, ascending=not descending, na_position="last")
    return df.reset_index(drop=True)