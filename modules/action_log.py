from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

import pandas as pd

from storage import database as db
from storage.database import StorageError, ValidationError


def _to_json(value: Any) -> Optional[str]:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, default=str)


def log_action(
    action_type: str,
    object_type: str,
    object_id: Optional[int],
    result: str,
    old_values: Any = None,
    new_values: Any = None,
    username: str = "system",
    user_id: Optional[int] = None,
    cur=None,
) -> None:
    sql = (
        "INSERT INTO action_log(action_type, object_type, object_id, result, "
        "username, user_id, old_values, new_values) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    params = (
        action_type,
        object_type,
        object_id,
        result,
        username,
        user_id,
        _to_json(old_values),
        _to_json(new_values),
    )
    if cur is not None:
        try:
            cur.execute(sql, params)
        except Exception as error:
            raise StorageError(f"Не удалось записать действие в журнал: {error}") from error
        return
    try:
        db.execute(sql, params)
    except StorageError:
        raise
    except Exception as error:
        raise StorageError(f"Не удалось записать действие в журнал: {error}") from error


def list_actions(
    action_type: Optional[str] = None,
    object_type: Optional[str] = None,
    result: Optional[str] = None,
    username: Optional[str] = None,
    user_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    search: Optional[str] = None,
    limit: int = 500,
) -> pd.DataFrame:
    sql = """
        SELECT id, created_at, action_type, object_type, object_id,
               result, username, user_id, old_values, new_values
        FROM action_log
        WHERE 1=1
    """
    params: list[Any] = []
    if action_type:
        sql += " AND action_type = %s"
        params.append(action_type)
    if object_type:
        sql += " AND object_type = %s"
        params.append(object_type)
    if result:
        sql += " AND result = %s"
        params.append(result)
    if username:
        sql += " AND username = %s"
        params.append(username)
    if user_id:
        sql += " AND user_id = %s"
        params.append(user_id)
    if date_from:
        sql += " AND created_at::date >= %s"
        params.append(date_from)
    if date_to:
        sql += " AND created_at::date <= %s"
        params.append(date_to)
    if search:
        pattern = f"%{search}%"
        sql += " AND (action_type ILIKE %s OR object_type ILIKE %s OR COALESCE(new_values::text, '') ILIKE %s)"
        params.extend([pattern, pattern, pattern])
    sql += " ORDER BY created_at DESC, id DESC LIMIT %s"
    params.append(limit)
    rows = db.fetch_all(sql, params)
    return pd.DataFrame(
        rows,
        columns=[
            "id", "created_at", "action_type", "object_type", "object_id",
            "result", "username", "user_id", "old_values", "new_values",
        ],
    )


def distinct_values(column: str) -> list[str]:
    if column not in ("action_type", "object_type", "result", "username"):
        raise ValidationError("Недопустимое поле для получения уникальных значений")
    rows = db.fetch_all(f"SELECT DISTINCT {column} AS v FROM action_log ORDER BY {column}")
    return [str(row["v"]) for row in rows if row["v"] is not None]