from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterable, NoReturn, Optional
from urllib.parse import urlparse

import psycopg2
from psycopg2 import errors as pg_errors
from psycopg2.extras import RealDictCursor


class AppError(Exception):
    pass


class StorageError(AppError):
    pass


class ValidationError(AppError):
    pass


class NotFoundError(AppError):
    pass


class ConflictError(AppError):
    pass


class AccessDeniedError(AppError):
    pass


def _connection_kwargs() -> dict[str, Any]:
    dsn = os.getenv("EJ_DSN")
    if dsn:
        return {"dsn": dsn}
    password = os.getenv("EJ_PASSWORD")
    if not password:
        raise StorageError("Не задана переменная EJ_DSN или EJ_PASSWORD")
    return {
        "host": os.getenv("EJ_HOST", "localhost"),
        "port": int(os.getenv("EJ_PORT", "5432")),
        "dbname": os.getenv("EJ_DB", "jornal"),
        "user": os.getenv("EJ_USER", "postgres"),
        "password": password,
    }


def _parse_dsn(dsn: str) -> dict[str, Any]:
    p = urlparse(dsn)
    return {
        "host": p.hostname or "localhost",
        "port": p.port or 5432,
        "user": p.username or "postgres",
        "password": p.password or "",
        "dbname": (p.path or "").lstrip("/") or os.getenv("EJ_DB", "jornal"),
    }


def _connect_raw(kwargs: dict[str, Any]):
    try:
        if "dsn" in kwargs:
            return psycopg2.connect(kwargs["dsn"])
        return psycopg2.connect(**kwargs)
    except UnicodeDecodeError as err:
        raise StorageError(
            "Ошибка подключения к PostgreSQL (сообщение libpq в CP1251). "
            "Проверьте, что служба PostgreSQL запущена и пароль пользователя postgres верный."
        ) from err
    except psycopg2.Error as err:
        raise StorageError(f"Не удалось подключиться к БД: {err}") from err


def ensure_database() -> bool:
    kwargs = _connection_kwargs()
    try:
        conn = _connect_raw(kwargs)
        conn.close()
        return False
    except StorageError:
        pass

    if "dsn" in kwargs:
        base = _parse_dsn(kwargs["dsn"])
    else:
        base = dict(kwargs)

    dbname = str(base.get("dbname") or "jornal")
    admin = dict(base)
    admin["dbname"] = "postgres"

    try:
        admin_conn = _connect_raw(admin)
    except StorageError as err:
        raise StorageError(
            "Не удалось подключиться к PostgreSQL. "
            "Проверьте службу PostgreSQL и пароль пользователя postgres. "
            f"Детали: {err}"
        ) from err

    try:
        admin_conn.autocommit = True
        with admin_conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (dbname,))
            if cur.fetchone() is None:
                safe = dbname.replace('"', '""')
                cur.execute(f'CREATE DATABASE "{safe}" ENCODING \'UTF8\'')
                return True
        return False
    except UnicodeDecodeError as err:
        raise StorageError(
            "Ошибка PostgreSQL при проверке/создании БД (кодировка CP1251)."
        ) from err
    except psycopg2.Error as err:
        raise StorageError(f"Не удалось создать БД «{dbname}»: {err}") from err
    finally:
        admin_conn.close()


def _translate_pg_error(error: Exception) -> NoReturn:
    if isinstance(error, pg_errors.UniqueViolation):
        raise ConflictError("Запись с такими уникальными данными уже существует") from error
    if isinstance(error, pg_errors.ForeignKeyViolation):
        raise ConflictError("Операция нарушает ссылочную целостность данных") from error
    if isinstance(error, pg_errors.CheckViolation):
        raise ValidationError("Данные нарушают ограничения таблицы") from error
    if isinstance(error, pg_errors.NotNullViolation):
        raise ValidationError("Не заполнено обязательное поле") from error
    raise StorageError(f"Ошибка базы данных: {error}") from error


@contextmanager
def get_connection():
    kwargs = _connection_kwargs()
    conn = _connect_raw(kwargs)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql: str, params: Optional[Iterable[Any]] = None) -> list[dict[str, Any]]:
    try:
        with get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                return [dict(row) for row in cur.fetchall()]
    except psycopg2.Error as err:
        _translate_pg_error(err)


def fetch_one(sql: str, params: Optional[Iterable[Any]] = None) -> Optional[dict[str, Any]]:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Optional[Iterable[Any]] = None) -> int:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                return cur.rowcount
    except psycopg2.Error as err:
        _translate_pg_error(err)


def execute_returning(sql: str, params: Optional[Iterable[Any]] = None) -> Any:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                row = cur.fetchone()
                return row[0] if row else None
    except psycopg2.Error as err:
        _translate_pg_error(err)