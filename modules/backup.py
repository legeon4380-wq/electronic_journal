from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import secrets
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from psycopg2.extras import Json, RealDictCursor

from modules import action_log, auth
from storage import database as db
from storage.database import ValidationError

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = Path(os.getenv("EJ_BACKUP_DIR", ROOT_DIR / "backups"))

TABLE_ORDER = [
    "users",
    "groups",
    "students",
    "subjects",
    "work_types",
    "lessons",
    "records",
    "action_log",
    "notifications",
]
JSONB_COLUMNS = {("action_log", "old_values"), ("action_log", "new_values")}


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def _serialize(data: dict[str, Any]) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, default=_json_default).encode("utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        gz.write(payload)
    return buf.getvalue()


def _deserialize(raw: bytes) -> dict[str, Any]:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as gz:
            payload = gz.read()
        return json.loads(payload.decode("utf-8"))
    except Exception as err:
        raise ValidationError(f"Файл резервной копии повреждён: {err}") from err


def dump_database() -> dict[str, Any]:
    tables: dict[str, list[dict[str, Any]]] = {}
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            for table in TABLE_ORDER:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
                    (table,),
                )
                cols = [r["column_name"] for r in cur.fetchall()]
                if not cols:
                    continue
                cur.execute(f'SELECT * FROM public."{table}" ORDER BY 1')
                rows = [dict(r) for r in cur.fetchall()]
                tables[table] = rows
    return {
        "meta": {
            "version": 1,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "tables": TABLE_ORDER,
        },
        "tables": tables,
    }


def create_backup(
    actor: Optional[dict] = None,
    label: str = "manual",
    dump_func=None,
) -> dict[str, Any]:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    data = (dump_func or dump_database)()
    raw = _serialize(data)
    checksum = hashlib.sha256(raw).hexdigest()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"backup_{ts}_{label}_{secrets.token_hex(3)}.json.gz"
    path = BACKUP_DIR / filename
    path.write_bytes(raw)
    meta_sidecar = path.with_suffix(path.suffix + ".sha256")
    meta_sidecar.write_text(checksum, encoding="utf-8")

    rows_total = sum(len(rows) for rows in data.get("tables", {}).values())
    if actor is not None:
        action_log.log_action(
            "backup_create",
            "backup",
            None,
            "success",
            new_values={
                "filename": filename,
                "label": label,
                "size": len(raw),
                "rows": rows_total,
                "sha256": checksum,
            },
            username=actor.get("username", "system"),
            user_id=actor.get("id"),
        )
    return {
        "filename": filename,
        "path": str(path),
        "created_at": data["meta"]["created_at"],
        "size": len(raw),
        "rows": rows_total,
        "label": label,
        "valid": True,
    }


def verify_backup_file(path_or_filename: str | Path) -> tuple[bool, str]:
    path = Path(path_or_filename)
    if not path.is_absolute():
        path = BACKUP_DIR / path
    if not path.exists():
        return False, "Файл не найден"
    try:
        raw = path.read_bytes()
    except OSError as err:
        return False, f"Не удалось прочитать файл: {err}"
    if not raw:
        return False, "Файл пуст"
    sidecar = path.with_suffix(path.suffix + ".sha256")
    if sidecar.exists():
        expected = sidecar.read_text(encoding="utf-8").strip()
        actual = hashlib.sha256(raw).hexdigest()
        if expected != actual:
            return False, "Контрольная сумма не совпадает (файл изменён)"
    try:
        data = _deserialize(raw)
    except ValidationError as err:
        return False, str(err)
    if not isinstance(data, dict) or "meta" not in data or "tables" not in data:
        return False, "Неверная структура резервной копии"
    for table in TABLE_ORDER:
        if table not in data["tables"]:
            return False, f"В копии отсутствует таблица {table}"
    return True, "Копия корректна"


def list_backups() -> list[dict[str, Any]]:
    if not BACKUP_DIR.exists():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(BACKUP_DIR.glob("*.json.gz"), reverse=True):
        ok, msg = verify_backup_file(path)
        created_at = ""
        rows_total = 0
        if ok:
            try:
                data = _deserialize(path.read_bytes())
                created_at = data["meta"].get("created_at", "")
                rows_total = sum(len(rows) for rows in data["tables"].values())
            except Exception:
                ok = False
                msg = "Ошибка чтения"
        items.append(
            {
                "filename": path.name,
                "path": str(path),
                "created_at": created_at,
                "size": path.stat().st_size,
                "rows": rows_total,
                "valid": ok,
                "message": msg,
            }
        )
    return items


def restore_backup(
    filename: str,
    actor: Optional[dict] = None,
    create_safety_copy: bool = True,
) -> dict[str, Any]:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    path = Path(filename)
    if not path.is_absolute():
        path = BACKUP_DIR / path
    ok, msg = verify_backup_file(path)
    if not ok:
        raise ValidationError(f"Восстановление невозможно: {msg}")

    safety = None
    if create_safety_copy:
        safety = create_backup(actor=actor, label="pre_restore")

    data = _deserialize(path.read_bytes())
    tables = data["tables"]
    restored_counts: dict[str, int] = {}

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE "
                + ", ".join(f'public."{t}"' for t in reversed(TABLE_ORDER))
                + " RESTART IDENTITY CASCADE"
            )
            for table in TABLE_ORDER:
                rows = tables.get(table, [])
                if not rows:
                    restored_counts[table] = 0
                    continue
                cols = list(rows[0].keys())
                col_list = ", ".join(f'"{c}"' for c in cols)
                placeholders = ", ".join(["%s"] * len(cols))
                sql = f'INSERT INTO public."{table}" ({col_list}) VALUES ({placeholders})'
                for row in rows:
                    values = []
                    for c in cols:
                        val = row.get(c)
                        if (table, c) in JSONB_COLUMNS and val is not None:
                            values.append(Json(val))
                        else:
                            values.append(val)
                    cur.execute(sql, tuple(values))
                restored_counts[table] = len(rows)

            for table in TABLE_ORDER:
                cur.execute(
                    "SELECT pg_get_serial_sequence(%s, 'id')",
                    (f"public.{table}",),
                )
                seq = cur.fetchone()
                if seq and seq[0]:
                    cur.execute(
                        f'SELECT setval(%s, COALESCE((SELECT MAX(id) FROM public."{table}"), 1), true)',
                        (seq[0],),
                    )

            action_log.log_action(
                "backup_restore",
                "backup",
                None,
                "success",
                new_values={
                    "source": path.name,
                    "safety_copy": safety["filename"] if safety else None,
                    "restored": restored_counts,
                },
                username=actor.get("username", "system") if actor else "system",
                user_id=actor.get("id") if actor else None,
                cur=cur,
            )

    return {
        "source": path.name,
        "safety_copy": safety,
        "restored": restored_counts,
    }