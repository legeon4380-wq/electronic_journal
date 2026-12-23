from __future__ import annotations

from typing import Optional

from modules import action_log, auth
from storage import database as db
from storage.database import (
    ConflictError,
    NotFoundError,
    ValidationError,
)


def _meta(actor: Optional[dict]) -> tuple[str, Optional[int]]:
    if actor:
        return actor.get("username", "system"), actor.get("id")
    return "system", None


def _load_student(student_id: int) -> dict:
    row = db.fetch_one(
        "SELECT id, group_id, full_name, is_archived FROM students WHERE id=%s",
        (student_id,),
    )
    if not row:
        raise NotFoundError("Студент не найден")
    return row


def check_can_archive(student_id: int) -> None:
    row = _load_student(student_id)
    if row.get("is_archived"):
        raise ValidationError("Студент уже находится в архиве")

    future = db.fetch_one(
        """
        SELECT COUNT(*) AS c
        FROM records r
        JOIN lessons l ON l.id = r.lesson_id
        WHERE r.student_id = %s AND l.lesson_date > CURRENT_DATE
        """,
        (student_id,),
    )
    if future and int(future["c"]) > 0:
        raise ValidationError(
            "Нельзя архивировать: у студента есть занятия в будущем"
        )

    debts = db.fetch_one(
        """
        SELECT COUNT(*) AS c
        FROM records r
        JOIN lessons l ON l.id = r.lesson_id
        WHERE r.student_id = %s
          AND l.lesson_date <= CURRENT_DATE
          AND r.grade IS NOT NULL
          AND r.grade < 3
        """,
        (student_id,),
    )
    if debts and int(debts["c"]) > 0:
        raise ValidationError(
            "Нельзя архивировать: у студента есть академические долги"
        )


def check_can_restore(student_id: int) -> None:
    row = _load_student(student_id)
    if not row.get("is_archived"):
        raise ValidationError("Студент не находится в архиве")
    group = db.fetch_one("SELECT id FROM groups WHERE id=%s", (row["group_id"],))
    if not group:
        raise ConflictError(
            "Нельзя восстановить: группа студента не найдена"
        )


def archive_student(student_id: int, actor: Optional[dict] = None) -> None:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    check_can_archive(student_id)

    username, user_id = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE students SET is_archived=TRUE, "
                "archived_at=CURRENT_TIMESTAMP, archived_by=%s WHERE id=%s",
                (user_id, student_id),
            )
            action_log.log_action(
                "archive",
                "student",
                student_id,
                "success",
                new_values={"is_archived": True, "archived_by": user_id},
                username=username,
                user_id=user_id,
                cur=cur,
            )


def restore_student(student_id: int, actor: Optional[dict] = None) -> None:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    check_can_restore(student_id)

    username, user_id = _meta(actor)
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE students SET is_archived=FALSE, archived_at=NULL, "
                "archived_by=NULL WHERE id=%s",
                (student_id,),
            )
            action_log.log_action(
                "restore",
                "student",
                student_id,
                "success",
                new_values={"is_archived": False},
                username=username,
                user_id=user_id,
                cur=cur,
            )
