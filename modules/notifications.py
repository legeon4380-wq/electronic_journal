from __future__ import annotations

from typing import Optional

import pandas as pd

from storage import database as db
from storage.database import ValidationError


def create_notification(
    user_id: int,
    title: str,
    message: str,
    event_type: str,
    related_object_type: Optional[str] = None,
    related_object_id: Optional[int] = None,
    cur=None,
) -> int:
    if not user_id:
        raise ValidationError("Не указан получатель уведомления")
    if not (title or "").strip():
        raise ValidationError("Пустой заголовок уведомления")
    if not (event_type or "").strip():
        raise ValidationError("Пустой тип события уведомления")
    sql = (
        "INSERT INTO notifications(user_id, title, message, event_type, "
        "related_object_type, related_object_id) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id"
    )
    params = (user_id, title.strip(), message or "", event_type.strip(), related_object_type, related_object_id)
    if cur is not None:
        cur.execute(sql, params)
        return int(cur.fetchone()["id"])
    return int(db.execute_returning(sql, params))


def notify_grade_saved(user_id, subject_name, grade, attendance, student_id, cur=None) -> int:
    grade_text = "без оценки" if grade is None else f"оценка {grade}"
    return create_notification(
        user_id=user_id,
        title="Новая или изменённая оценка",
        message=f"Дисциплина «{subject_name}»: {grade_text}, посещаемость «{attendance}».",
        event_type="grade_assigned",
        related_object_type="student",
        related_object_id=student_id,
        cur=cur,
    )


def notify_at_risk(user_id, subject_name, reason, student_id, cur=None) -> int:
    return create_notification(
        user_id=user_id,
        title="Внимание: риск неаттестации",
        message=f"Дисциплина «{subject_name}»: {reason}.",
        event_type="at_risk",
        related_object_type="student",
        related_object_id=student_id,
        cur=cur,
    )


def notify_lesson_created(user_id, subject_name, lesson_date, topic, lesson_id, cur=None) -> int:
    return create_notification(
        user_id=user_id,
        title="Новое занятие в журнале",
        message=f"Дисциплина «{subject_name}», {lesson_date}: {topic}.",
        event_type="lesson_created",
        related_object_type="lesson",
        related_object_id=lesson_id,
        cur=cur,
    )


def notify_account_event(user_id, event, details, cur=None) -> int:
    return create_notification(
        user_id=user_id,
        title=f"Безопасность учётной записи: {event}",
        message=details,
        event_type="account_security",
        related_object_type="user",
        related_object_id=user_id,
        cur=cur,
    )


def list_notifications(user_id: int, unread_only: bool = False, limit: int = 200) -> pd.DataFrame:
    sql = """
        SELECT id, user_id, title, message, event_type, is_read, created_at,
               related_object_type, related_object_id
        FROM notifications
        WHERE user_id = %s
    """
    params: list = [user_id]
    if unread_only:
        sql += " AND is_read = FALSE"
    sql += " ORDER BY created_at DESC, id DESC LIMIT %s"
    params.append(limit)
    rows = db.fetch_all(sql, params)
    return pd.DataFrame(
        rows,
        columns=[
            "id", "user_id", "title", "message", "event_type",
            "is_read", "created_at", "related_object_type", "related_object_id",
        ],
    )


def count_unread(user_id: int) -> int:
    row = db.fetch_one(
        "SELECT COUNT(*) AS c FROM notifications WHERE user_id=%s AND is_read=FALSE",
        (user_id,),
    )
    return int(row["c"]) if row else 0


def mark_read(notification_id: int, user_id: int) -> None:
    row = db.fetch_one(
        "SELECT id FROM notifications WHERE id=%s AND user_id=%s",
        (notification_id, user_id),
    )
    if not row:
        raise ValidationError("Уведомление не найдено или принадлежит другому пользователю")
    db.execute(
        "UPDATE notifications SET is_read=TRUE WHERE id=%s AND user_id=%s",
        (notification_id, user_id),
    )


def mark_all_read(user_id: int) -> int:
    return db.execute(
        "UPDATE notifications SET is_read=TRUE WHERE user_id=%s AND is_read=FALSE",
        (user_id,),
    )