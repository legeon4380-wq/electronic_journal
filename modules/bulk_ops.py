from __future__ import annotations

from typing import Any, Optional

from psycopg2.extras import RealDictCursor

from modules import action_log, auth, catalog_manager
from storage import database as db
from storage.database import NotFoundError, ValidationError


def bulk_save_records(
    lesson_id: int,
    items: list[dict[str, Any]],
    actor: Optional[dict] = None,
) -> dict[str, Any]:
    if actor is not None:
        auth.require_permission(actor, "edit_grades")
    lesson = db.fetch_one(
        "SELECT id, group_id, subject_id FROM lessons WHERE id=%s", (lesson_id,)
    )
    if not lesson:
        raise NotFoundError("Занятие не найдено")
    if actor is not None:
        auth.require_subject_access(actor, lesson["subject_id"], edit=True)

    processed = 0
    success = 0
    errors: list[dict[str, Any]] = []

    meta_username = actor.get("username", "system") if actor else "system"
    meta_user_id = actor.get("id") if actor else None

    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            for item in items:
                processed += 1
                student_id = item.get("student_id")
                grade_raw = item.get("grade")
                attendance_raw = item.get("attendance")
                cur.execute("SAVEPOINT sp_bulk_record")
                try:
                    if student_id is None:
                        raise ValidationError("не указан student_id")
                    student_id_int = int(student_id)
                    clean_grade = catalog_manager.validate_grade(grade_raw)
                    clean_attendance = catalog_manager.validate_attendance(attendance_raw)

                    cur.execute(
                        "SELECT id, group_id, user_id, full_name FROM students WHERE id=%s",
                        (student_id_int,),
                    )
                    student = cur.fetchone()
                    if not student:
                        raise ValidationError("студент не найден")
                    catalog_manager.validate_student_group(
                        lesson["group_id"], student["group_id"]
                    )

                    cur.execute(
                        """
                        INSERT INTO records(lesson_id, student_id, grade, attendance)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (lesson_id, student_id)
                        DO UPDATE SET grade=EXCLUDED.grade, attendance=EXCLUDED.attendance
                        RETURNING id
                        """,
                        (lesson_id, student_id_int, clean_grade, clean_attendance),
                    )
                    rec = cur.fetchone()
                    record_id = int(rec["id"]) if rec else None
                    action_log.log_action(
                        "bulk_update",
                        "record",
                        record_id,
                        "success",
                        new_values={
                            "lesson_id": lesson_id,
                            "student_id": student_id_int,
                            "grade": clean_grade,
                            "attendance": clean_attendance,
                        },
                        username=meta_username,
                        user_id=meta_user_id,
                        cur=cur,
                    )
                    cur.execute("RELEASE SAVEPOINT sp_bulk_record")
                    success += 1
                except Exception as error:
                    cur.execute("ROLLBACK TO SAVEPOINT sp_bulk_record")
                    cur.execute("RELEASE SAVEPOINT sp_bulk_record")
                    errors.append(
                        {"student_id": student_id, "error": str(error), "item": item}
                    )

            action_log.log_action(
                "bulk_save_records",
                "lesson",
                lesson_id,
                "success",
                new_values={
                    "processed": processed,
                    "success": success,
                    "failed": len(errors),
                },
                username=meta_username,
                user_id=meta_user_id,
                cur=cur,
            )

    return {
        "processed": processed,
        "success": success,
        "failed": len(errors),
        "errors": errors,
    }


def bulk_transfer_students(
    student_ids: list[int],
    target_group_id: int,
    actor: Optional[dict] = None,
) -> dict[str, Any]:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    target_group = db.fetch_one(
        "SELECT id, name FROM groups WHERE id=%s", (target_group_id,)
    )
    if not target_group:
        raise NotFoundError("Целевая группа не найдена")

    processed = 0
    success = 0
    errors: list[dict[str, Any]] = []
    transferred: list[int] = []

    meta_username = actor.get("username", "system") if actor else "system"
    meta_user_id = actor.get("id") if actor else None

    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            for sid in student_ids:
                processed += 1
                cur.execute("SAVEPOINT sp_bulk_transfer")
                try:
                    sid_int = int(sid)
                    cur.execute(
                        "SELECT id, group_id, full_name FROM students WHERE id=%s",
                        (sid_int,),
                    )
                    student = cur.fetchone()
                    if not student:
                        raise ValidationError("студент не найден")
                    old_group_id = int(student["group_id"])
                    if old_group_id == int(target_group_id):
                        raise ValidationError("студент уже состоит в целевой группе")
                    cur.execute(
                        "UPDATE students SET group_id=%s WHERE id=%s",
                        (target_group_id, sid_int),
                    )
                    action_log.log_action(
                        "bulk_transfer",
                        "student",
                        sid_int,
                        "success",
                        old_values={"group_id": old_group_id},
                        new_values={
                            "group_id": target_group_id,
                            "group_name": target_group["name"],
                        },
                        username=meta_username,
                        user_id=meta_user_id,
                        cur=cur,
                    )
                    cur.execute("RELEASE SAVEPOINT sp_bulk_transfer")
                    transferred.append(sid_int)
                    success += 1
                except Exception as error:
                    cur.execute("ROLLBACK TO SAVEPOINT sp_bulk_transfer")
                    cur.execute("RELEASE SAVEPOINT sp_bulk_transfer")
                    errors.append({"student_id": sid, "error": str(error)})

            action_log.log_action(
                "bulk_transfer_students",
                "group",
                target_group_id,
                "success",
                new_values={
                    "processed": processed,
                    "success": success,
                    "failed": len(errors),
                    "student_ids": transferred,
                },
                username=meta_username,
                user_id=meta_user_id,
                cur=cur,
            )

    return {
        "processed": processed,
        "success": success,
        "failed": len(errors),
        "errors": errors,
        "target_group": target_group["name"],
    }