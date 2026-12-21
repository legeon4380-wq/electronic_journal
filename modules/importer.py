from __future__ import annotations

import csv
import io
import json
from typing import Any, Optional

import pandas as pd

from modules import action_log, auth
from storage import database as db
from storage.database import ValidationError

ALLOWED_EXTENSIONS = (".csv", ".xlsx", ".json")
COLUMN_ALIASES = {
    "full_name": ("full_name", "фио", "студент", "name"),
    "student_card_num": ("student_card_num", "номер зачётки", "номер зачетки", "card", "зачетка"),
    "group_name": ("group_name", "группа", "group"),
    "group_id": ("group_id", "id_группы", "id группы"),
}
REQUIRED_FIELDS = ("full_name", "student_card_num")


def _normalize_headers(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for raw in headers:
        clean = (raw or "").strip().lower().replace("ё", "е")
        for canonical, aliases in COLUMN_ALIASES.items():
            if clean in [a.replace("ё", "е") for a in aliases]:
                mapping[raw] = canonical
                break
    return mapping


def _normalize_row(row: dict[str, Any], header_map: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        canonical = header_map.get(key)
        if canonical is None:
            continue
        if isinstance(value, float) and pd.isna(value):
            value = None
        elif isinstance(value, str):
            value = value.strip()
            if value == "":
                value = None
        result[canonical] = value
    return result


def _parse_csv(raw: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValidationError("Не удалось определить кодировку CSV (ожидается UTF-8)")
    if not text.strip():
        raise ValidationError("CSV-файл пуст")
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValidationError("В CSV отсутствует строка заголовков")
    rows = [dict(r) for r in reader]
    return rows, list(reader.fieldnames)


def _parse_json(raw: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise ValidationError("JSON-файл должен быть в кодировке UTF-8") from err
    if not text.strip():
        raise ValidationError("JSON-файл пуст")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise ValidationError(f"Некорректный JSON: {err}") from err
    if isinstance(data, dict):
        for key in ("students", "items", "data", "records"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list) or not data:
        raise ValidationError("JSON должен содержать непустой список объектов")
    if not all(isinstance(item, dict) for item in data):
        raise ValidationError("Каждый элемент JSON должен быть объектом")
    headers: list[str] = []
    for item in data:
        for k in item.keys():
            if k not in headers:
                headers.append(k)
    return data, headers


def _parse_xlsx(raw: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        df = pd.read_excel(io.BytesIO(raw), dtype=object)
    except Exception as err:
        raise ValidationError(f"Не удалось прочитать XLSX: {err}") from err
    if df.empty:
        raise ValidationError("XLSX-файл не содержит данных")
    headers = [str(c) for c in df.columns]
    rows = df.to_dict(orient="records")
    return rows, headers


def _parse_file(raw: bytes, filename: str) -> tuple[list[dict[str, Any]], list[str]]:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        return _parse_csv(raw)
    if name.endswith(".json"):
        return _parse_json(raw)
    if name.endswith(".xlsx"):
        return _parse_xlsx(raw)
    raise ValidationError(
        "Неподдерживаемый формат файла. Допустимы расширения: .csv, .xlsx, .json"
    )


def analyze_import(
    raw: bytes,
    filename: str,
    actor: Optional[dict] = None,
) -> dict[str, Any]:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    if not raw:
        raise ValidationError("Файл пуст")
    rows, headers = _parse_file(raw, filename)
    if not headers:
        raise ValidationError("В файле отсутствуют заголовки колонок")

    header_map = _normalize_headers(headers)
    canonical_headers = set(header_map.values())
    missing_cols = [f for f in REQUIRED_FIELDS if f not in canonical_headers]
    if missing_cols:
        raise ValidationError(
            f"В файле отсутствуют обязательные колонки: {', '.join(missing_cols)}"
        )
    if "group_name" not in canonical_headers and "group_id" not in canonical_headers:
        raise ValidationError(
            "В файле должна быть колонка группы: group_name (название) или group_id"
        )

    groups = db.fetch_all("SELECT id, name FROM groups")
    group_by_id = {int(g["id"]): g for g in groups}
    group_by_name = {str(g["name"]).strip().lower(): g for g in groups}

    existing_rows = db.fetch_all("SELECT student_card_num FROM students")
    existing_cards = {str(r["student_card_num"]).strip() for r in existing_rows}

    seen_cards: set[str] = set()
    valid_rows: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []

    for index, raw_row in enumerate(rows, start=2):
        row = _normalize_row(raw_row, header_map)
        errors: list[str] = []
        full_name = row.get("full_name")
        card = row.get("student_card_num")
        group_name = row.get("group_name")
        group_id = row.get("group_id")

        if not full_name or not str(full_name).strip():
            errors.append("не заполнено обязательное поле full_name")
        if not card or not str(card).strip():
            errors.append("не заполнено обязательное поле student_card_num")
        if card is not None and not isinstance(card, (str, int)):
            errors.append("student_card_num должен быть строкой или числом")

        resolved_group = None
        if group_id is not None and str(group_id).strip() != "":
            try:
                gid = int(group_id)
            except (TypeError, ValueError):
                errors.append("group_id должен быть целым числом")
            else:
                resolved_group = group_by_id.get(gid)
                if resolved_group is None:
                    errors.append(f"группа с id={gid} не найдена")
        elif group_name is not None and str(group_name).strip() != "":
            resolved_group = group_by_name.get(str(group_name).strip().lower())
            if resolved_group is None:
                errors.append(f"группа «{group_name}» не найдена")
        else:
            errors.append("не указана группа (group_name или group_id)")

        if card is not None and str(card).strip():
            card_str = str(card).strip()
            if card_str in existing_cards:
                errors.append("дубликат: студент с таким номером зачётки уже есть в БД")
            elif card_str in seen_cards:
                errors.append("дубликат внутри файла: номер зачётки повторяется")
            else:
                seen_cards.add(card_str)

        if errors:
            invalid_rows.append(
                {"row_number": index, "data": raw_row, "errors": "; ".join(errors)}
            )
            continue

        valid_rows.append(
            {
                "row_number": index,
                "group_id": int(resolved_group["id"]),
                "group_name": resolved_group["name"],
                "full_name": str(full_name).strip(),
                "student_card_num": str(card).strip(),
            }
        )

    return {
        "filename": filename,
        "total_rows": len(rows),
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "preview": pd.DataFrame(
            [
                {
                    "Строка": r["row_number"],
                    "ФИО": r["full_name"],
                    "Номер зачётки": r["student_card_num"],
                    "Группа": r["group_name"],
                }
                for r in valid_rows
            ]
        ),
    }


def execute_import(valid_rows: list[dict[str, Any]], actor: Optional[dict] = None) -> dict[str, int]:
    if actor is not None:
        auth.require_permission(actor, "manage_catalogs")
    if not valid_rows:
        return {"inserted": 0, "skipped": 0}

    meta_username = actor.get("username", "system") if actor else "system"
    meta_user_id = actor.get("id") if actor else None

    inserted = 0
    skipped = 0
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for row in valid_rows:
                cur.execute(
                    """
                    INSERT INTO students(group_id, full_name, student_card_num)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (student_card_num) DO NOTHING
                    RETURNING id
                    """,
                    (row["group_id"], row["full_name"], row["student_card_num"]),
                )
                fetched = cur.fetchone()
                if fetched is None:
                    skipped += 1
                else:
                    inserted += 1
            action_log.log_action(
                "import",
                "student",
                None,
                "success",
                new_values={
                    "inserted": inserted,
                    "skipped_duplicates": skipped,
                    "source_rows": len(valid_rows),
                },
                username=meta_username,
                user_id=meta_user_id,
                cur=cur,
            )
    return {"inserted": inserted, "skipped": skipped}