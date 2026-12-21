from __future__ import annotations

import csv
import io
import random
from datetime import date
from typing import Optional

from psycopg2.extras import RealDictCursor

from modules import action_log, analytics, auth, notifications
from storage import database as db
from storage.database import (
    AccessDeniedError,
    ConflictError,
    NotFoundError,
    ValidationError,
)

ATTENDANCE_VALUES = ("П", "Н", "У", "Б")
MIN_GRADE = 2
MAX_GRADE = 5
REQUIRED_CSV_COLUMNS = {"full_name", "student_card_num"}


def _meta(actor: Optional[dict]) -> dict:
    if actor:
        return {"username": actor.get("username", "system"), "user_id": actor.get("id")}
    return {"username": "system", "user_id": None}


def _require(actor: Optional[dict], perm: str) -> None:
    if actor is not None:
        auth.require_permission(actor, perm)


def validate_name(value: str, field: str = "Название") -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{field} не может быть пустым")
    if len(text) > 150:
        raise ValidationError(f"{field}: превышена длина 150 символов")
    return text


def validate_course(course: int) -> int:
    try:
        value = int(course)
    except (TypeError, ValueError):
        raise ValidationError("Курс должен быть числом 1..6")
    if not (1 <= value <= 6):
        raise ValidationError("Курс должен быть в диапазоне 1..6")
    return value


def validate_semester(semester: int) -> int:
    try:
        value = int(semester)
    except (TypeError, ValueError):
        raise ValidationError("Семестр должен быть положительным числом")
    if value <= 0:
        raise ValidationError("Семестр должен быть больше 0")
    return value


def validate_weight(weight: float) -> float:
    try:
        value = float(weight)
    except (TypeError, ValueError):
        raise ValidationError("Вес должен быть числом больше 0")
    if value <= 0:
        raise ValidationError("Вес должен быть больше 0")
    return round(value, 2)


def validate_grade(grade) -> Optional[int]:
    if grade is None or grade == "":
        return None
    try:
        value = int(grade)
    except (TypeError, ValueError):
        raise ValidationError("Оценка должна быть целым числом 2..5 или пустой")
    if not (MIN_GRADE <= value <= MAX_GRADE):
        raise ValidationError(f"Оценка должна быть в диапазоне {MIN_GRADE}..{MAX_GRADE}")
    return value


def validate_attendance(attendance: str) -> str:
    value = (attendance or "").strip().upper()
    if value not in ATTENDANCE_VALUES:
        raise ValidationError("Статус посещаемости должен быть П, Н, У или Б")
    return value


def validate_student_group(lesson_group_id: int, student_group_id: int) -> None:
    if int(lesson_group_id) != int(student_group_id):
        raise ValidationError("Студент не принадлежит группе занятия")


def list_groups(search: Optional[str] = None, actor: Optional[dict] = None) -> list[dict]:
    if actor is not None and actor.get("role") == "student":
        if not actor.get("student_id"):
            raise AccessDeniedError("Учётная запись не привязана к студенту")
        if search:
            return db.fetch_all(
                """
                SELECT g.id, g.name, g.course, g.admission_year
                FROM groups g
                JOIN students s ON s.group_id = g.id
                WHERE s.id = %s AND g.name ILIKE %s
                """,
                (actor["student_id"], f"%{search.strip()}%"),
            )
        return db.fetch_all(
            """
            SELECT g.id, g.name, g.course, g.admission_year
            FROM groups g
            JOIN students s ON s.group_id = g.id
            WHERE s.id = %s
            """,
            (actor["student_id"],),
        )
    if actor is not None and actor.get("role") == "teacher":
        if search:
            return db.fetch_all(
                """
                SELECT DISTINCT g.id, g.name, g.course, g.admission_year
                FROM groups g
                JOIN lessons l ON l.group_id = g.id
                JOIN subjects sub ON sub.id = l.subject_id
                WHERE sub.teacher_user_id = %s AND g.name ILIKE %s
                ORDER BY g.name
                """,
                (actor["id"], f"%{search.strip()}%"),
            )
        return db.fetch_all(
            """
            SELECT DISTINCT g.id, g.name, g.course, g.admission_year
            FROM groups g
            JOIN lessons l ON l.group_id = g.id
            JOIN subjects sub ON sub.id = l.subject_id
            WHERE sub.teacher_user_id = %s
            ORDER BY g.name
            """,
            (actor["id"],),
        )
    if search:
        return db.fetch_all(
            "SELECT id, name, course, admission_year FROM groups WHERE name ILIKE %s ORDER BY name",
            (f"%{search.strip()}%",),
        )
    return db.fetch_all("SELECT id, name, course, admission_year FROM groups ORDER BY name")


def get_group(group_id: int) -> dict:
    row = db.fetch_one(
        "SELECT id, name, course, admission_year FROM groups WHERE id=%s",
        (group_id,),
    )
    if not row:
        raise NotFoundError("Группа не найдена")
    return row


def create_group(name: str, course: int, admission_year: int, actor: Optional[dict] = None) -> int:
    _require(actor, "manage_catalogs")
    clean_name = validate_name(name, "Название группы")
    clean_course = validate_course(course)
    try:
        year = int(admission_year)
    except (TypeError, ValueError):
        raise ValidationError("Год поступления должен быть числом")
    if year < 2000 or year > 2100:
        raise ValidationError("Год поступления вне допустимого диапазона")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO groups(name, course, admission_year) VALUES (%s,%s,%s) RETURNING id",
                (clean_name, clean_course, year),
            )
            new_id = int(cur.fetchone()["id"])
            action_log.log_action(
                "create", "group", new_id, "success",
                new_values={"name": clean_name, "course": clean_course, "admission_year": year},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    return new_id


def update_group(group_id: int, name: str, course: int, admission_year: int, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_group(group_id)
    clean_name = validate_name(name, "Название группы")
    clean_course = validate_course(course)
    try:
        year = int(admission_year)
    except (TypeError, ValueError):
        raise ValidationError("Год поступления должен быть числом")
    if year < 2000 or year > 2100:
        raise ValidationError("Год поступления вне допустимого диапазона")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "UPDATE groups SET name=%s, course=%s, admission_year=%s WHERE id=%s",
                (clean_name, clean_course, year, group_id),
            )
            action_log.log_action(
                "update", "group", group_id, "success",
                old_values=old,
                new_values={"name": clean_name, "course": clean_course, "admission_year": year},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )


def delete_group(group_id: int, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_group(group_id)
    meta = _meta(actor)
    try:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM groups WHERE id=%s", (group_id,))
                action_log.log_action(
                    "delete", "group", group_id, "success",
                    old_values=old,
                    username=meta["username"], user_id=meta["user_id"], cur=cur,
                )
    except ConflictError:
        action_log.log_action(
            "delete", "group", group_id, "error: conflict", old_values=old,
            username=meta["username"], user_id=meta["user_id"],
        )
        raise


def list_students(group_id: Optional[int] = None, search: Optional[str] = None, actor: Optional[dict] = None) -> list[dict]:
    if actor is not None:
        if actor.get("role") == "student":
            raise AccessDeniedError("Студенту недоступен список всех студентов")
        if actor.get("role") == "teacher":
            return db.fetch_all(
                """
                SELECT s.id, s.group_id, s.full_name, s.student_card_num, s.user_id
                FROM students s
                WHERE EXISTS (
                    SELECT 1 FROM lessons l
                    JOIN subjects sub ON sub.id = l.subject_id
                    WHERE l.group_id = s.group_id AND sub.teacher_user_id = %s
                )
                ORDER BY s.full_name
                """,
                (actor["id"],),
            )
    conditions = []
    params: list = []
    if group_id is not None:
        conditions.append("group_id=%s")
        params.append(group_id)
    if search:
        conditions.append("(full_name ILIKE %s OR student_card_num ILIKE %s)")
        pattern = f"%{search.strip()}%"
        params.extend([pattern, pattern])
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return db.fetch_all(
        f"SELECT id, group_id, full_name, student_card_num, user_id FROM students {where} ORDER BY full_name",
        params,
    )


def get_student(student_id: int) -> dict:
    row = db.fetch_one(
        "SELECT id, group_id, full_name, student_card_num, user_id FROM students WHERE id=%s",
        (student_id,),
    )
    if not row:
        raise NotFoundError("Студент не найден")
    return row


def create_student(group_id: int, full_name: str, student_card_num: str, actor: Optional[dict] = None) -> int:
    _require(actor, "manage_catalogs")
    get_group(group_id)
    clean_name = validate_name(full_name, "ФИО студента")
    card = validate_name(student_card_num, "Номер зачётки")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO students(group_id, full_name, student_card_num) VALUES (%s,%s,%s) RETURNING id",
                (group_id, clean_name, card),
            )
            new_id = int(cur.fetchone()["id"])
            action_log.log_action(
                "create", "student", new_id, "success",
                new_values={"group_id": group_id, "full_name": clean_name, "student_card_num": card},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    return new_id


def update_student(student_id: int, group_id: int, full_name: str, student_card_num: str, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_student(student_id)
    get_group(group_id)
    clean_name = validate_name(full_name, "ФИО студента")
    card = validate_name(student_card_num, "Номер зачётки")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "UPDATE students SET group_id=%s, full_name=%s, student_card_num=%s WHERE id=%s",
                (group_id, clean_name, card, student_id),
            )
            action_log.log_action(
                "update", "student", student_id, "success",
                old_values=old,
                new_values={"group_id": group_id, "full_name": clean_name, "student_card_num": card},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )


def delete_student(student_id: int, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_student(student_id)
    meta = _meta(actor)
    try:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM students WHERE id=%s", (student_id,))
                action_log.log_action(
                    "delete", "student", student_id, "success",
                    old_values=old,
                    username=meta["username"], user_id=meta["user_id"], cur=cur,
                )
    except ConflictError:
        action_log.log_action(
            "delete", "student", student_id, "error: conflict", old_values=old,
            username=meta["username"], user_id=meta["user_id"],
        )
        raise


def parse_students_csv(raw: bytes | str) -> list[dict]:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig")
    if not raw or not raw.strip():
        raise ValidationError("Файл пустой")
    reader = csv.DictReader(io.StringIO(raw))
    if reader.fieldnames is None:
        raise ValidationError("Не удалось прочитать заголовки CSV")
    missing = REQUIRED_CSV_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValidationError(f"В CSV отсутствуют колонки: {', '.join(sorted(missing))}")
    rows = []
    for line_no, row in enumerate(reader, start=2):
        full_name = (row.get("full_name") or "").strip()
        card = (row.get("student_card_num") or "").strip()
        if not full_name or not card:
            raise ValidationError(f"Строка {line_no}: пустое ФИО или номер зачётки")
        rows.append({"full_name": full_name, "student_card_num": card})
    if not rows:
        raise ValidationError("В файле нет записей")
    return rows


def import_students_csv(group_id: int, raw: bytes | str, actor: Optional[dict] = None) -> int:
    _require(actor, "manage_catalogs")
    get_group(group_id)
    parsed = parse_students_csv(raw)
    inserted = 0
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for row in parsed:
                try:
                    cur.execute(
                        "INSERT INTO students(group_id, full_name, student_card_num) VALUES (%s,%s,%s)",
                        (group_id, row["full_name"], row["student_card_num"]),
                    )
                    inserted += cur.rowcount
                except Exception as error:
                    conn.rollback()
                    if "duplicate key" in str(error).lower() or "unique" in str(error).lower():
                        raise ConflictError(f"Дубликат номера зачётки: {row['student_card_num']}") from error
                    raise ValidationError(f"Ошибка в строке для {row['full_name']}: {error}") from error
    action_log.log_action(
        "import", "student", group_id, "success",
        new_values={"group_id": group_id, "inserted": inserted},
        username=meta["username"], user_id=meta["user_id"],
    )
    return inserted


def list_subjects(search: Optional[str] = None, actor: Optional[dict] = None) -> list[dict]:
    if actor is not None:
        if actor.get("role") == "teacher":
            if search:
                return db.fetch_all(
                    "SELECT id, name, semester, teacher_name, teacher_user_id FROM subjects "
                    "WHERE teacher_user_id=%s AND name ILIKE %s ORDER BY semester, name",
                    (actor["id"], f"%{search.strip()}%"),
                )
            return db.fetch_all(
                "SELECT id, name, semester, teacher_name, teacher_user_id FROM subjects "
                "WHERE teacher_user_id=%s ORDER BY semester, name",
                (actor["id"],),
            )
        if actor.get("role") == "student" and actor.get("student_id"):
            return db.fetch_all(
                """
                SELECT DISTINCT sub.id, sub.name, sub.semester, sub.teacher_name, sub.teacher_user_id
                FROM subjects sub
                JOIN lessons l ON l.subject_id = sub.id
                JOIN records r ON r.lesson_id = l.id
                WHERE r.student_id = %s
                ORDER BY sub.semester, sub.name
                """,
                (actor["student_id"],),
            )
    if search:
        return db.fetch_all(
            "SELECT id, name, semester, teacher_name, teacher_user_id FROM subjects "
            "WHERE name ILIKE %s ORDER BY semester, name",
            (f"%{search.strip()}%",),
        )
    return db.fetch_all(
        "SELECT id, name, semester, teacher_name, teacher_user_id FROM subjects ORDER BY semester, name"
    )


def get_subject(subject_id: int) -> dict:
    row = db.fetch_one(
        "SELECT id, name, semester, teacher_name, teacher_user_id FROM subjects WHERE id=%s",
        (subject_id,),
    )
    if not row:
        raise NotFoundError("Дисциплина не найдена")
    return row


def create_subject(name: str, semester: int, teacher_name: str, teacher_user_id: Optional[int] = None, actor: Optional[dict] = None) -> int:
    _require(actor, "manage_catalogs")
    clean_name = validate_name(name, "Название дисциплины")
    clean_semester = validate_semester(semester)
    clean_teacher = validate_name(teacher_name, "ФИО преподавателя")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO subjects(name, semester, teacher_name, teacher_user_id) "
                "VALUES (%s,%s,%s,%s) RETURNING id",
                (clean_name, clean_semester, clean_teacher, teacher_user_id),
            )
            new_id = int(cur.fetchone()["id"])
            action_log.log_action(
                "create", "subject", new_id, "success",
                new_values={
                    "name": clean_name, "semester": clean_semester,
                    "teacher_name": clean_teacher, "teacher_user_id": teacher_user_id,
                },
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    return new_id


def update_subject(subject_id: int, name: str, semester: int, teacher_name: str, teacher_user_id: Optional[int] = None, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_subject(subject_id)
    clean_name = validate_name(name, "Название дисциплины")
    clean_semester = validate_semester(semester)
    clean_teacher = validate_name(teacher_name, "ФИО преподавателя")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "UPDATE subjects SET name=%s, semester=%s, teacher_name=%s, teacher_user_id=%s WHERE id=%s",
                (clean_name, clean_semester, clean_teacher, teacher_user_id, subject_id),
            )
            action_log.log_action(
                "update", "subject", subject_id, "success",
                old_values=old,
                new_values={
                    "name": clean_name, "semester": clean_semester,
                    "teacher_name": clean_teacher, "teacher_user_id": teacher_user_id,
                },
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )


def delete_subject(subject_id: int, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = get_subject(subject_id)
    meta = _meta(actor)
    try:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM subjects WHERE id=%s", (subject_id,))
                action_log.log_action(
                    "delete", "subject", subject_id, "success",
                    old_values=old,
                    username=meta["username"], user_id=meta["user_id"], cur=cur,
                )
    except ConflictError:
        action_log.log_action(
            "delete", "subject", subject_id, "error: conflict", old_values=old,
            username=meta["username"], user_id=meta["user_id"],
        )
        raise


def list_work_types() -> list[dict]:
    return db.fetch_all("SELECT id, name, weight FROM work_types ORDER BY name")


def create_work_type(name: str, weight: float, actor: Optional[dict] = None) -> int:
    _require(actor, "manage_catalogs")
    clean_name = validate_name(name, "Название типа работы")
    clean_weight = validate_weight(weight)
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO work_types(name, weight) VALUES (%s,%s) RETURNING id",
                (clean_name, clean_weight),
            )
            new_id = int(cur.fetchone()["id"])
            action_log.log_action(
                "create", "work_type", new_id, "success",
                new_values={"name": clean_name, "weight": clean_weight},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    return new_id


def update_work_type(work_type_id: int, name: str, weight: float, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = db.fetch_one("SELECT id, name, weight FROM work_types WHERE id=%s", (work_type_id,))
    if not old:
        raise NotFoundError("Тип работы не найден")
    clean_name = validate_name(name, "Название типа работы")
    clean_weight = validate_weight(weight)
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "UPDATE work_types SET name=%s, weight=%s WHERE id=%s",
                (clean_name, clean_weight, work_type_id),
            )
            action_log.log_action(
                "update", "work_type", work_type_id, "success",
                old_values=old,
                new_values={"name": clean_name, "weight": clean_weight},
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )


def delete_work_type(work_type_id: int, actor: Optional[dict] = None) -> None:
    _require(actor, "manage_catalogs")
    old = db.fetch_one("SELECT id, name, weight FROM work_types WHERE id=%s", (work_type_id,))
    if not old:
        raise NotFoundError("Тип работы не найден")
    meta = _meta(actor)
    try:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM work_types WHERE id=%s", (work_type_id,))
                action_log.log_action(
                    "delete", "work_type", work_type_id, "success",
                    old_values=old,
                    username=meta["username"], user_id=meta["user_id"], cur=cur,
                )
    except ConflictError:
        action_log.log_action(
            "delete", "work_type", work_type_id, "error: conflict", old_values=old,
            username=meta["username"], user_id=meta["user_id"],
        )
        raise


def list_lessons(group_id: Optional[int] = None, subject_id: Optional[int] = None, actor: Optional[dict] = None) -> list[dict]:
    conditions = []
    params: list = []
    if group_id is not None:
        conditions.append("l.group_id=%s")
        params.append(group_id)
    if subject_id is not None:
        if actor is not None and actor.get("role") == "teacher":
            auth.require_subject_access(actor, subject_id, edit=False)
        conditions.append("l.subject_id=%s")
        params.append(subject_id)
    if actor is not None:
        if actor.get("role") == "teacher":
            conditions.append("sub.teacher_user_id=%s")
            params.append(actor["id"])
        elif actor.get("role") == "student":
            if not actor.get("student_id"):
                return []
            conditions.append(
                "(l.group_id=(SELECT group_id FROM students WHERE id=%s) "
                "OR EXISTS (SELECT 1 FROM records r WHERE r.lesson_id=l.id AND r.student_id=%s))"
            )
            params.append(actor["student_id"])
            params.append(actor["student_id"])
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return db.fetch_all(
        f"""
        SELECT l.id, l.group_id, l.subject_id, l.work_type_id,
               l.lesson_date, l.topic,
               s.name AS subject_name,
               wt.name AS work_type_name,
               wt.weight
        FROM lessons l
        JOIN subjects s ON s.id = l.subject_id
        JOIN work_types wt ON wt.id = l.work_type_id
        {where}
        ORDER BY l.lesson_date, l.id
        """,
        params,
    )


def get_lesson(lesson_id: int) -> dict:
    row = db.fetch_one(
        """
        SELECT l.id, l.group_id, l.subject_id, l.work_type_id,
               l.lesson_date, l.topic, wt.weight
        FROM lessons l
        JOIN work_types wt ON wt.id = l.work_type_id
        WHERE l.id=%s
        """,
        (lesson_id,),
    )
    if not row:
        raise NotFoundError("Занятие не найдено")
    return row


def create_lesson(group_id: int, subject_id: int, work_type_id: int, lesson_date, topic: str, actor: Optional[dict] = None) -> int:
    if actor is not None:
        auth.require_permission(actor, "manage_lessons")
        auth.require_subject_access(actor, subject_id, edit=True)
    get_group(group_id)
    subject = get_subject(subject_id)
    if not db.fetch_one("SELECT id FROM work_types WHERE id=%s", (work_type_id,)):
        raise NotFoundError("Тип работы не найден")
    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValidationError("Тема занятия не может быть пустой")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO lessons(group_id, subject_id, work_type_id, lesson_date, topic) "
                "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                (group_id, subject_id, work_type_id, lesson_date, clean_topic),
            )
            new_id = int(cur.fetchone()["id"])
            action_log.log_action(
                "create", "lesson", new_id, "success",
                new_values={
                    "group_id": group_id, "subject_id": subject_id,
                    "work_type_id": work_type_id,
                    "lesson_date": str(lesson_date), "topic": clean_topic,
                },
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    try:
        students_in_group = db.fetch_all(
            "SELECT user_id FROM students WHERE group_id=%s AND user_id IS NOT NULL",
            (group_id,),
        )
        for row in students_in_group:
            notifications.notify_lesson_created(
                row["user_id"], subject["name"], str(lesson_date), clean_topic, new_id
            )
    except Exception:
        pass
    return new_id


def update_lesson(lesson_id: int, group_id: int, subject_id: int, work_type_id: int, lesson_date, topic: str, actor: Optional[dict] = None) -> None:
    old = get_lesson(lesson_id)
    if actor is not None:
        auth.require_permission(actor, "manage_lessons")
        auth.require_subject_access(actor, old["subject_id"], edit=True)
        auth.require_subject_access(actor, subject_id, edit=True)
    get_group(group_id)
    get_subject(subject_id)
    if not db.fetch_one("SELECT id FROM work_types WHERE id=%s", (work_type_id,)):
        raise NotFoundError("Тип работы не найден")
    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValidationError("Тема занятия не может быть пустой")
    meta = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "UPDATE lessons SET group_id=%s, subject_id=%s, work_type_id=%s, lesson_date=%s, topic=%s WHERE id=%s",
                (group_id, subject_id, work_type_id, lesson_date, clean_topic, lesson_id),
            )
            action_log.log_action(
                "update", "lesson", lesson_id, "success",
                old_values=old,
                new_values={
                    "group_id": group_id, "subject_id": subject_id,
                    "work_type_id": work_type_id,
                    "lesson_date": str(lesson_date), "topic": clean_topic,
                },
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )


def delete_lesson(lesson_id: int, actor: Optional[dict] = None) -> None:
    old = get_lesson(lesson_id)
    if actor is not None:
        auth.require_permission(actor, "manage_lessons")
        auth.require_subject_access(actor, old["subject_id"], edit=True)
    meta = _meta(actor)
    try:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM lessons WHERE id=%s", (lesson_id,))
                action_log.log_action(
                    "delete", "lesson", lesson_id, "success",
                    old_values=old,
                    username=meta["username"], user_id=meta["user_id"], cur=cur,
                )
    except ConflictError:
        action_log.log_action(
            "delete", "lesson", lesson_id, "error: conflict", old_values=old,
            username=meta["username"], user_id=meta["user_id"],
        )
        raise


def get_journal_rows(lesson_id: int, actor: Optional[dict] = None) -> list[dict]:
    lesson = get_lesson(lesson_id)
    if actor is not None:
        if actor.get("role") == "teacher":
            auth.require_subject_access(actor, lesson["subject_id"], edit=False)
        elif actor.get("role") == "student":
            if not actor.get("student_id"):
                raise AccessDeniedError("Учётная запись студента не привязана к студенту")
    sql = """
        SELECT s.id AS student_id, s.full_name,
               r.grade, r.attendance,
               wt.weight
        FROM students s
        JOIN lessons l ON l.id = %s
        JOIN work_types wt ON wt.id = l.work_type_id
        LEFT JOIN records r ON r.lesson_id = l.id AND r.student_id = s.id
        WHERE s.group_id = l.group_id OR r.id IS NOT NULL
    """
    params: list = [lesson_id]
    if actor is not None and actor.get("role") == "student":
        sql += " AND s.id = %s"
        params.append(actor["student_id"])
    sql += " ORDER BY s.full_name"
    return db.fetch_all(sql, params)


def _save_record_tx(lesson_id, student_id, grade, attendance, old, meta):
    action_type = "update" if old else "create"
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO records(lesson_id, student_id, grade, attendance)
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (lesson_id, student_id)
                DO UPDATE SET grade=EXCLUDED.grade, attendance=EXCLUDED.attendance
                RETURNING id
                """,
                (lesson_id, student_id, grade, attendance),
            )
            record_id = int(cur.fetchone()["id"])
            action_log.log_action(
                action_type, "record", record_id, "success",
                old_values=dict(old) if old else None,
                new_values={
                    "lesson_id": lesson_id, "student_id": student_id,
                    "grade": grade, "attendance": attendance,
                },
                username=meta["username"], user_id=meta["user_id"], cur=cur,
            )
    return record_id


def save_record(lesson_id, student_id, grade, attendance, actor=None):
    clean_grade = validate_grade(grade)
    clean_attendance = validate_attendance(attendance)
    lesson = db.fetch_one("SELECT id, group_id, subject_id FROM lessons WHERE id=%s", (lesson_id,))
    if not lesson:
        raise NotFoundError("Занятие не найдено")
    if actor is not None:
        auth.require_permission(actor, "edit_grades")
        auth.require_subject_access(actor, lesson["subject_id"], edit=True)
    student = db.fetch_one(
        "SELECT id, group_id, full_name, user_id FROM students WHERE id=%s", (student_id,)
    )
    if not student:
        raise NotFoundError("Студент не найден")
    validate_student_group(lesson["group_id"], student["group_id"])
    old = db.fetch_one(
        "SELECT grade, attendance FROM records WHERE lesson_id=%s AND student_id=%s",
        (lesson_id, student_id),
    )
    meta = _meta(actor)
    _save_record_tx(lesson_id, student_id, clean_grade, clean_attendance, old, meta)
    try:
        subject = db.fetch_one("SELECT name FROM subjects WHERE id=%s", (lesson["subject_id"],))
        subject_name = subject["name"] if subject else f"subject #{lesson['subject_id']}"
        if student.get("user_id"):
            notifications.notify_grade_saved(
                student["user_id"], subject_name, clean_grade, clean_attendance, student_id
            )
            at_risk, reason = analytics.check_student_at_risk(
                student_id, lesson["group_id"], lesson["subject_id"]
            )
            if at_risk:
                notifications.notify_at_risk(
                    student["user_id"], subject_name, reason, student_id
                )
    except Exception:
        pass


def seed_demo_data() -> dict:
    auth.ensure_default_users()
    if list_groups():
        return {"groups": 0, "students": 0, "lessons": 0, "records": 0}
    random.seed(42)
    groups_count = 0
    students_count = 0
    lessons_count = 0
    records_count = 0
    group_specs = [("ИСП-21", 2, 2024), ("ИСП-22", 2, 2024)]
    group_ids = []
    for name, course, year in group_specs:
        gid = int(
            db.execute_returning(
                "INSERT INTO groups(name, course, admission_year) VALUES (%s,%s,%s) RETURNING id",
                (name, course, year),
            )
        )
        group_ids.append(gid)
        groups_count += 1
    student_ids_by_group: dict[int, list[int]] = {}
    letters = "АБВГДЕЖЗИКЛМНОПРСТУФХ"
    for gid in group_ids:
        ids = []
        for i in range(1, 16):
            full_name = f"Студент {letters[i-1]}.{letters[i-1]}. №{i:02d}"
            card = f"24{gid}{i:03d}"
            sid = int(
                db.execute_returning(
                    "INSERT INTO students(group_id, full_name, student_card_num) VALUES (%s,%s,%s) RETURNING id",
                    (gid, full_name, card),
                )
            )
            ids.append(sid)
            students_count += 1
        student_ids_by_group[gid] = ids
    subject_specs = [
        ("Базы данных", 1, "Смирнов А.В."),
        ("Программирование", 1, "Иванов И.И."),
        ("Веб-технологии", 2, "Петров П.П."),
        ("Сети", 2, "Сидоров С.С."),
    ]
    subject_ids = []
    for name, semester, teacher in subject_specs:
        sid = int(
            db.execute_returning(
                "INSERT INTO subjects(name, semester, teacher_name) VALUES (%s,%s,%s) RETURNING id",
                (name, semester, teacher),
            )
        )
        subject_ids.append(sid)
    work_type_specs = [("Лекция", 1.0), ("Лабораторная", 1.5), ("Экзамен", 2.0)]
    work_type_ids = []
    for name, weight in work_type_specs:
        wid = int(
            db.execute_returning(
                "INSERT INTO work_types(name, weight) VALUES (%s,%s) RETURNING id",
                (name, weight),
            )
        )
        work_type_ids.append(wid)
    dates_pool = [
        date(2026, 9, 5), date(2026, 9, 12), date(2026, 9, 19),
        date(2026, 10, 3), date(2026, 10, 10), date(2026, 10, 17),
        date(2026, 11, 7), date(2026, 11, 14), date(2026, 11, 21),
        date(2026, 12, 5), date(2026, 12, 12), date(2026, 12, 15),
    ]
    grades_pool = [2, 3, 4, 5, None, None, 4, 5, 3, 4, 5]
    attendance_pool = ["П", "П", "П", "П", "П", "П", "Н", "У", "Б"]
    for gid in group_ids:
        for i, lesson_date in enumerate(dates_pool):
            subj = subject_ids[i % len(subject_ids)]
            wt = work_type_ids[i % len(work_type_ids)]
            topic = f"Тема занятия {i+1}"
            lid = int(
                db.execute_returning(
                    "INSERT INTO lessons(group_id, subject_id, work_type_id, lesson_date, topic) "
                    "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                    (gid, subj, wt, lesson_date, topic),
                )
            )
            lessons_count += 1
            for sid in student_ids_by_group[gid]:
                grade = random.choice(grades_pool)
                attendance = random.choice(attendance_pool)
                db.execute(
                    "INSERT INTO records(lesson_id, student_id, grade, attendance) VALUES (%s,%s,%s,%s)",
                    (lid, sid, grade, attendance),
                )
                records_count += 1
    teacher = db.fetch_one("SELECT id FROM users WHERE username='teacher'")
    if teacher and subject_ids:
        db.execute(
            "UPDATE subjects SET teacher_user_id=%s WHERE id=%s",
            (teacher["id"], subject_ids[0]),
        )
    student_user = db.fetch_one("SELECT id FROM users WHERE username='student'")
    if student_user:
        first_group = group_ids[0]
        first_student = student_ids_by_group[first_group][0]
        db.execute("UPDATE students SET full_name='Иванов И.И.' WHERE id=%s", (first_student,))
        db.execute(
            "UPDATE students SET user_id=%s WHERE id=%s",
            (student_user["id"], first_student),
        )
        db.execute(
            "UPDATE users SET full_name='Иванов И.И.' WHERE id=%s",
            (student_user["id"],),
        )
    action_log.log_action(
        "seed", "system", None, "success",
        new_values={
            "groups": groups_count, "students": students_count,
            "lessons": lessons_count, "records": records_count,
        },
    )
    return {
        "groups": groups_count, "students": students_count,
        "lessons": lessons_count, "records": records_count,
    }