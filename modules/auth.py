from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Optional

import pandas as pd
from psycopg2.extras import RealDictCursor

from modules import action_log, notifications
from storage import database as db
from storage.database import (
    AccessDeniedError,
    ConflictError,
    NotFoundError,
    ValidationError,
)

ITERATIONS = 120_000
ROLES = ("admin", "teacher", "student")
ROLE_LABELS = {
    "admin": "Администратор",
    "teacher": "Преподаватель",
    "student": "Студент",
}

ROLE_PERMISSIONS = {
    "admin": {
        "manage_users",
        "manage_catalogs",
        "manage_lessons",
        "edit_grades",
        "view_all",
        "view_statistics",
        "export_all",
        "view_action_log",
        "view_admin_panel",
        "view_notifications",
        "manage_profile",
    },
    "teacher": {
        "manage_lessons",
        "edit_grades",
        "view_statistics",
        "export_subjects",
        "view_notifications",
        "manage_profile",
    },
    "student": {
        "view_own",
        "export_own",
        "view_own_statistics",
        "view_notifications",
        "manage_profile",
    },
}


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS
    )
    return f"pbkdf2_sha256${ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, dk_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters)
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def validate_username(username: str) -> str:
    value = (username or "").strip().lower()
    if not value:
        raise ValidationError("Логин не может быть пустым")
    if len(value) < 3 or len(value) > 50:
        raise ValidationError("Логин должен быть от 3 до 50 символов")
    if not re.fullmatch(r"[a-z0-9_.-]+", value):
        raise ValidationError("Логин может содержать только латиницу, цифры, точку, дефис и подчёркивание")
    return value


def validate_password(password: str) -> str:
    value = password or ""
    if len(value) < 6:
        raise ValidationError("Пароль должен содержать минимум 6 символов")
    if len(value) > 128:
        raise ValidationError("Пароль слишком длинный")
    return value


def validate_role(role: str) -> str:
    value = (role or "").strip().lower()
    if value not in ROLES:
        raise ValidationError("Недопустимая роль. Доступны: admin, teacher, student")
    return value


def has_permission(user: Optional[dict], permission: str) -> bool:
    if not user:
        return False
    if not user.get("is_active", True):
        return False
    role = user.get("role")
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_permission(user: Optional[dict], permission: str) -> None:
    if not user:
        raise AccessDeniedError("Требуется авторизация")
    if not user.get("is_active", True):
        raise AccessDeniedError("Учётная запись заблокирована")
    if not has_permission(user, permission):
        raise AccessDeniedError(
            f"Недостаточно прав для операции «{permission}» (роль: {user.get('role')})"
        )


def require_role(user: Optional[dict], roles: tuple[str, ...]) -> None:
    if not user:
        raise AccessDeniedError("Требуется авторизация")
    if user.get("role") not in roles:
        raise AccessDeniedError(f"Операция доступна только ролям: {', '.join(roles)}")


def _actor_meta(actor: Optional[dict]) -> tuple[str, Optional[int]]:
    if actor:
        return actor.get("username", "system"), actor.get("id")
    return "system", None


def get_user_by_id(user_id: int) -> dict:
    row = db.fetch_one(
        """
        SELECT u.id, u.username, u.password_hash, u.full_name, u.email,
               u.role, u.is_active, u.created_at, u.last_login,
               s.id AS student_id
        FROM users u
        LEFT JOIN students s ON s.user_id = u.id
        WHERE u.id = %s
        """,
        (user_id,),
    )
    if not row:
        raise NotFoundError("Пользователь не найден")
    return row


def get_user_by_username(username: str) -> Optional[dict]:
    return db.fetch_one(
        """
        SELECT u.id, u.username, u.password_hash, u.full_name, u.email,
               u.role, u.is_active, u.created_at, u.last_login,
               s.id AS student_id
        FROM users u
        LEFT JOIN students s ON s.user_id = u.id
        WHERE u.username = %s
        """,
        ((username or "").strip().lower(),),
    )


def _public_user(row: dict) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "email": row.get("email"),
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "student_id": row.get("student_id"),
        "last_login": row.get("last_login"),
    }


def authenticate(username: str, password: str) -> dict:
    clean_username = (username or "").strip().lower()
    if not clean_username or not password:
        raise ValidationError("Введите логин и пароль")
    row = get_user_by_username(clean_username)
    if not row or not verify_password(password, row["password_hash"]):
        action_log.log_action(
            "login", "user", row["id"] if row else None,
            "error: invalid credentials", username=clean_username,
        )
        raise ValidationError("Неверный логин или пароль")
    if not row["is_active"]:
        action_log.log_action(
            "login", "user", row["id"], "error: blocked",
            username=row["username"], user_id=row["id"],
        )
        raise AccessDeniedError("Учётная запись заблокирована администратором")
    db.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s", (row["id"],))
    user = _public_user(row)
    action_log.log_action(
        "login", "user", user["id"], "success",
        username=user["username"], user_id=user["id"],
    )
    return user


def list_users(
    actor: dict,
    search: Optional[str] = None,
    role: Optional[str] = None,
    active: Optional[bool] = None,
    sort_by: str = "username",
    descending: bool = False,
) -> pd.DataFrame:
    require_permission(actor, "view_admin_panel")
    sql = """
        SELECT u.id, u.username, u.full_name, u.email, u.role, u.is_active,
               u.created_at, u.last_login, s.id AS student_id
        FROM users u
        LEFT JOIN students s ON s.user_id = u.id
        WHERE 1=1
    """
    params: list = []
    if search:
        pattern = f"%{search.strip()}%"
        sql += " AND (u.username ILIKE %s OR u.full_name ILIKE %s OR COALESCE(u.email,'') ILIKE %s)"
        params.extend([pattern, pattern, pattern])
    if role:
        sql += " AND u.role = %s"
        params.append(role)
    if active is not None:
        sql += " AND u.is_active = %s"
        params.append(bool(active))
    rows = db.fetch_all(sql, params)
    df = pd.DataFrame(
        rows,
        columns=[
            "id", "username", "full_name", "email", "role",
            "is_active", "created_at", "last_login", "student_id",
        ],
    )
    if df.empty:
        return df
    if sort_by in df.columns:
        df = df.sort_values(by=sort_by, ascending=not descending, na_position="last")
    return df.reset_index(drop=True)


def create_user(
    actor: Optional[dict],
    username: str,
    password: str,
    full_name: str,
    role: str = "student",
    email: Optional[str] = None,
    student_id: Optional[int] = None,
) -> int:
    if actor is not None:
        require_permission(actor, "manage_users")
    clean_username = validate_username(username)
    clean_password = validate_password(password)
    clean_role = validate_role(role)
    clean_full_name = (full_name or "").strip()
    if not clean_full_name:
        raise ValidationError("ФИО не может быть пустым")
    existing = db.fetch_one("SELECT id FROM users WHERE username=%s", (clean_username,))
    if existing:
        raise ConflictError("Логин уже занят")
    clean_email = (email or "").strip() or None
    if student_id is not None:
        if clean_role != "student":
            raise ValidationError("Привязка к студенту допустима только для роли student")
        student = db.fetch_one(
            "SELECT id, user_id FROM students WHERE id=%s", (student_id,)
        )
        if not student:
            raise NotFoundError("Студент для привязки не найден")
        if student.get("user_id") is not None:
            raise ConflictError("У выбранного студента уже есть учётная запись")
    password_hash = hash_password(clean_password)
    username_log, user_id_log = _actor_meta(actor)
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO users(username, password_hash, full_name, email, role, is_active) "
                "VALUES (%s,%s,%s,%s,%s,TRUE) RETURNING id",
                (clean_username, password_hash, clean_full_name, clean_email, clean_role),
            )
            new_id = int(cur.fetchone()["id"])
            if student_id is not None:
                cur.execute(
                    "UPDATE students SET user_id=%s WHERE id=%s AND user_id IS NULL",
                    (new_id, student_id),
                )
                if cur.rowcount == 0:
                    raise ConflictError("У выбранного студента уже есть учётная запись")
            action_log.log_action(
                "create", "user", new_id, "success",
                new_values={
                    "username": clean_username,
                    "full_name": clean_full_name,
                    "role": clean_role,
                    "student_id": student_id,
                },
                username=username_log, user_id=user_id_log, cur=cur,
            )
    return new_id


def update_profile(actor: dict, full_name: str, email: Optional[str]) -> None:
    require_permission(actor, "manage_profile")
    clean_full_name = (full_name or "").strip()
    if not clean_full_name:
        raise ValidationError("ФИО не может быть пустым")
    clean_email = (email or "").strip() or None
    old = get_user_by_id(actor["id"])
    db.execute(
        "UPDATE users SET full_name=%s, email=%s WHERE id=%s",
        (clean_full_name, clean_email, actor["id"]),
    )
    actor["full_name"] = clean_full_name
    actor["email"] = clean_email
    action_log.log_action(
        "update", "user_profile", actor["id"], "success",
        old_values={"full_name": old["full_name"], "email": old["email"]},
        new_values={"full_name": clean_full_name, "email": clean_email},
        username=actor["username"], user_id=actor["id"],
    )


def change_password(actor: dict, old_password: str, new_password: str) -> None:
    require_permission(actor, "manage_profile")
    row = get_user_by_id(actor["id"])
    if not verify_password(old_password, row["password_hash"]):
        raise ValidationError("Старый пароль указан неверно")
    clean_new = validate_password(new_password)
    if old_password == clean_new:
        raise ValidationError("Новый пароль не должен совпадать со старым")
    db.execute(
        "UPDATE users SET password_hash=%s WHERE id=%s",
        (hash_password(clean_new), actor["id"]),
    )
    action_log.log_action(
        "change_password", "user", actor["id"], "success",
        username=actor["username"], user_id=actor["id"],
    )
    notifications.notify_account_event(
        actor["id"], "пароль изменён", "Пароль вашей учётной записи был успешно изменён."
    )


def _active_admins_count() -> int:
    row = db.fetch_one(
        "SELECT COUNT(*) AS c FROM users WHERE role='admin' AND is_active=TRUE"
    )
    return int(row["c"]) if row else 0


def set_user_active(actor: dict, user_id: int, is_active: bool) -> None:
    require_permission(actor, "manage_users")
    target = get_user_by_id(user_id)
    if not is_active and target["role"] == "admin" and target["is_active"]:
        if _active_admins_count() <= 1:
            raise ValidationError("Нельзя заблокировать последнего активного администратора")
    if not is_active and actor["id"] == user_id:
        raise ValidationError("Нельзя заблокировать собственную учётную запись")
    db.execute("UPDATE users SET is_active=%s WHERE id=%s", (bool(is_active), user_id))
    action_log.log_action(
        "block" if not is_active else "unblock", "user", user_id, "success",
        old_values={"is_active": bool(target["is_active"])},
        new_values={"is_active": bool(is_active)},
        username=actor["username"], user_id=actor["id"],
    )
    notifications.notify_account_event(
        user_id,
        "аккаунт заблокирован" if not is_active else "аккаунт разблокирован",
        "Доступ к учётной записи был ограничен." if not is_active else "Доступ к учётной записи восстановлен.",
    )


def change_user_role(actor: dict, user_id: int, new_role: str) -> None:
    require_permission(actor, "manage_users")
    clean_role = validate_role(new_role)
    target = get_user_by_id(user_id)
    if target["role"] == clean_role:
        return
    if target["role"] == "admin" and clean_role != "admin" and target["is_active"]:
        if _active_admins_count() <= 1:
            raise ValidationError("Нельзя понизить роль последнего активного администратора")
    db.execute("UPDATE users SET role=%s WHERE id=%s", (clean_role, user_id))
    action_log.log_action(
        "change_role", "user", user_id, "success",
        old_values={"role": target["role"]},
        new_values={"role": clean_role},
        username=actor["username"], user_id=actor["id"],
    )
    notifications.notify_account_event(
        user_id, "роль изменена",
        f"Ваша роль изменена: {ROLE_LABELS.get(target['role'], target['role'])} → {ROLE_LABELS.get(clean_role, clean_role)}.",
    )


def delete_user(actor: dict, user_id: int) -> None:
    require_permission(actor, "manage_users")
    target = get_user_by_id(user_id)
    if actor["id"] == user_id:
        raise ValidationError("Нельзя удалить собственную учётную запись")
    if target["role"] == "admin" and target["is_active"]:
        if _active_admins_count() <= 1:
            raise ValidationError("Нельзя удалить последнего активного администратора")
    db.execute("UPDATE students SET user_id=NULL WHERE user_id=%s", (user_id,))
    db.execute("DELETE FROM users WHERE id=%s", (user_id,))
    action_log.log_action(
        "delete", "user", user_id, "success",
        old_values={"username": target["username"], "role": target["role"]},
        username=actor["username"], user_id=actor["id"],
    )


def user_stats(actor: dict) -> dict:
    require_permission(actor, "view_admin_panel")
    row = db.fetch_one(
        """
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE is_active) AS active,
            COUNT(*) FILTER (WHERE NOT is_active) AS blocked,
            COUNT(*) FILTER (WHERE role='admin') AS admins,
            COUNT(*) FILTER (WHERE role='teacher') AS teachers,
            COUNT(*) FILTER (WHERE role='student') AS students
        FROM users
        """
    )
    if not row:
        return {"total": 0, "active": 0, "blocked": 0, "admins": 0, "teachers": 0, "students": 0}
    return {k: int(v or 0) for k, v in row.items()}


def get_teacher_subject_ids(user_id: int) -> list[int]:
    rows = db.fetch_all(
        "SELECT id FROM subjects WHERE teacher_user_id=%s ORDER BY id",
        (user_id,),
    )
    return [int(r["id"]) for r in rows]


def can_access_subject(user: Optional[dict], subject_id: int, edit: bool = False) -> bool:
    if not user or not user.get("is_active", True):
        return False
    if user["role"] == "admin":
        return True
    if user["role"] == "teacher":
        subject = db.fetch_one(
            "SELECT id, teacher_user_id FROM subjects WHERE id=%s", (subject_id,)
        )
        return bool(subject and subject.get("teacher_user_id") == user["id"])
    if user["role"] == "student" and not edit:
        return True
    return False


def require_subject_access(user: Optional[dict], subject_id: int, edit: bool = False) -> None:
    if not user:
        raise AccessDeniedError("Требуется авторизация")
    if user["role"] == "student" and edit:
        raise AccessDeniedError("Студент не может изменять дисциплины и оценки")
    if not can_access_subject(user, subject_id, edit):
        raise AccessDeniedError("Нет доступа к выбранной дисциплине")


def require_student_self(user: Optional[dict], student_id: int) -> None:
    if not user:
        raise AccessDeniedError("Требуется авторизация")
    if user["role"] == "student" and user.get("student_id") != student_id:
        raise AccessDeniedError("Студент может просматривать только собственные данные")


def refresh_user(user_id: int) -> dict:
    row = get_user_by_id(user_id)
    if not row.get("is_active", True):
        raise AccessDeniedError("Учётная запись заблокирована администратором")
    return _public_user(row)


def ensure_default_users() -> None:
    row = db.fetch_one("SELECT COUNT(*) AS c FROM users")
    if row and int(row["c"]) > 0:
        return
    admin_id = create_user(None, "admin", "admin123", "Администратор Системы", role="admin")
    teacher_id = create_user(None, "teacher", "teacher123", "Смирнов А.В.", role="teacher")
    student_id = create_user(None, "student", "student123", "Иванов И.И.", role="student")
    subject = db.fetch_one("SELECT id FROM subjects WHERE name=%s", ("Базы данных",))
    if subject:
        db.execute("UPDATE subjects SET teacher_user_id=%s WHERE id=%s", (teacher_id, subject["id"]))
    student_row = db.fetch_one("SELECT id FROM students WHERE full_name=%s", ("Иванов И.И.",))
    if student_row:
        db.execute("UPDATE students SET user_id=%s WHERE id=%s", (student_id, student_row["id"]))
    action_log.log_action(
        "seed", "user", admin_id, "success",
        new_values={"users": ["admin", "teacher", "student"]},
    )