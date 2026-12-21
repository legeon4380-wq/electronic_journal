from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterable, Optional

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


def get_dsn() -> str:
    dsn = os.getenv("EJ_DSN")
    if not dsn:
        raise StorageError(
            "Не задана переменная EJ_DSN. Пример: "
            "postgresql://postgres:postgres@localhost:5432/electronic_journal"
        )
    return dsn


def _translate_pg_error(error: Exception) -> None:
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
    try:
        conn = psycopg2.connect(get_dsn())
    except psycopg2.Error as error:
        raise StorageError(f"Не удалось подключиться к БД: {error}") from error
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql: str, params: Optional[Iterable[Any]] = None) -> list[dict]:
    try:
        with get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                return [dict(row) for row in cur.fetchall()]
    except psycopg2.Error as error:
        _translate_pg_error(error)


def fetch_one(sql: str, params: Optional[Iterable[Any]] = None) -> Optional[dict]:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Optional[Iterable[Any]] = None) -> int:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                return cur.rowcount
    except psycopg2.Error as error:
        _translate_pg_error(error)


def execute_returning(sql: str, params: Optional[Iterable[Any]] = None) -> Any:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params) if params is not None else None)
                row = cur.fetchone()
                return row[0] if row else None
    except psycopg2.Error as error:
        _translate_pg_error(error)