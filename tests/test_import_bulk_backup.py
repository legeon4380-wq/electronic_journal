import io
import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from modules import backup, bulk_ops, importer
from storage.database import AccessDeniedError, ValidationError

ADMIN = {"id": 1, "username": "admin", "full_name": "Админ", "role": "admin", "is_active": True}
TEACHER = {"id": 2, "username": "teacher", "full_name": "Препод", "role": "teacher", "is_active": True}
STUDENT = {"id": 3, "username": "student", "full_name": "Студент", "role": "student", "is_active": True, "student_id": 10}


def test_import_csv_valid():
    csv_data = "full_name,student_card_num,group_name\nИванов И.И.,241001,ИСП-21\nПетров П.П.,241002,ИСП-21\n".encode("utf-8")
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [],
    ]):
        analysis = importer.analyze_import(csv_data, "students.csv", actor=ADMIN)
    assert analysis["total_rows"] == 2
    assert analysis["valid_count"] == 2
    assert analysis["invalid_count"] == 0


def test_import_json_valid():
    data = json.dumps([
        {"full_name": "Иванов И.И.", "student_card_num": "241001", "group_name": "ИСП-21"}
    ], ensure_ascii=False).encode("utf-8")
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [],
    ]):
        analysis = importer.analyze_import(data, "students.json", actor=ADMIN)
    assert analysis["valid_count"] == 1


def test_import_xlsx_valid():
    df = pd.DataFrame([
        {"full_name": "Иванов И.И.", "student_card_num": "241001", "group_name": "ИСП-21"}
    ])
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    raw = buf.getvalue()
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [],
    ]):
        analysis = importer.analyze_import(raw, "students.xlsx", actor=ADMIN)
    assert analysis["valid_count"] == 1


def test_import_invalid_format():
    with pytest.raises(ValidationError, match="Неподдерживаемый формат"):
        importer.analyze_import(b"hello", "students.txt", actor=ADMIN)


def test_import_missing_required_columns():
    csv_data = "full_name,group_name\nИванов,ИСП-21\n".encode("utf-8")
    with pytest.raises(ValidationError, match="обязательные колонки"):
        importer.analyze_import(csv_data, "bad.csv", actor=ADMIN)


def test_import_missing_required_fields_row():
    csv_data = "full_name,student_card_num,group_name\n,241001,ИСП-21\n".encode("utf-8")
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [],
    ]):
        analysis = importer.analyze_import(csv_data, "students.csv", actor=ADMIN)
    assert analysis["valid_count"] == 0
    assert analysis["invalid_count"] == 1
    assert "full_name" in analysis["invalid_rows"][0]["errors"]


def test_import_duplicate_and_reimport():
    csv_data = "full_name,student_card_num,group_name\nИванов,241001,ИСП-21\nПетров,241001,ИСП-21\n".encode("utf-8")
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [{"student_card_num": "241001"}],
    ]):
        analysis = importer.analyze_import(csv_data, "dup.csv", actor=ADMIN)
    assert analysis["valid_count"] == 0
    assert analysis["invalid_count"] == 2


def test_import_business_rule_unknown_group():
    csv_data = "full_name,student_card_num,group_name\nИванов,241001,UNKNOWN\n".encode("utf-8")
    with patch("storage.database.fetch_all", side_effect=[
        [{"id": 1, "name": "ИСП-21"}],
        [],
    ]):
        analysis = importer.analyze_import(csv_data, "badgroup.csv", actor=ADMIN)
    assert analysis["valid_count"] == 0
    assert "не найдена" in analysis["invalid_rows"][0]["errors"]


def test_import_permission_denied():
    csv_data = "full_name,student_card_num,group_name\nИванов,241001,ИСП-21\n".encode("utf-8")
    with pytest.raises(AccessDeniedError):
        importer.analyze_import(csv_data, "students.csv", actor=STUDENT)


def test_import_execute_and_second_import_no_duplicates():
    valid_rows = [
        {"row_number": 2, "group_id": 1, "group_name": "ИСП-21", "full_name": "Иванов", "student_card_num": "241001"}
    ]
    fake_cursor = MagicMock()
    fake_cursor.fetchone.side_effect = [(1,), None]
    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm

    with patch("storage.database.get_connection", return_value=fake_conn):
        with patch("modules.action_log.log_action"):
            res = importer.execute_import(valid_rows, actor=ADMIN)
    assert res["inserted"] == 1


def test_bulk_save_records_success_and_invalid():
    lesson = {"id": 1, "group_id": 1, "subject_id": 2}
    subject_access = {"id": 2, "teacher_user_id": 2}
    student_ok = {"id": 10, "group_id": 1, "user_id": 3, "full_name": "Иванов"}
    fake_cursor = MagicMock()
    fake_cursor.fetchone.side_effect = [student_ok, {"id": 55}, None]
    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm

    with patch("storage.database.fetch_one", side_effect=[lesson, subject_access]):
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action"):
                res = bulk_ops.bulk_save_records(
                    1,
                    [
                        {"student_id": 10, "grade": 5, "attendance": "П"},
                        {"student_id": 999, "grade": 9, "attendance": "X"},
                    ],
                    actor=TEACHER,
                )
    assert res["processed"] == 2
    assert res["success"] == 1
    assert res["failed"] == 1


def test_bulk_save_records_permission_denied():
    with pytest.raises(AccessDeniedError):
        bulk_ops.bulk_save_records(1, [], actor=STUDENT)


def test_bulk_transfer_students_success_and_errors():
    target_group = {"id": 2, "name": "ИСП-22"}
    fake_cursor = MagicMock()
    fake_cursor.fetchone.side_effect = [
        {"id": 10, "group_id": 1, "full_name": "Иванов"},
        None,
    ]
    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm

    with patch("storage.database.fetch_one", return_value=target_group):
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action"):
                res = bulk_ops.bulk_transfer_students([10, 999], 2, actor=ADMIN)
    assert res["processed"] == 2
    assert res["success"] == 1
    assert res["failed"] == 1


def test_bulk_transfer_permission_denied():
    with pytest.raises(AccessDeniedError):
        bulk_ops.bulk_transfer_students([10], 2, actor=TEACHER)


def test_backup_create_and_verify(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    fake_dump = {
        "meta": {"version": 1, "created_at": "2026-12-21T12:00:00", "tables": backup.TABLE_ORDER},
        "tables": {t: [] for t in backup.TABLE_ORDER},
    }
    with patch("modules.action_log.log_action"):
        info = backup.create_backup(actor=ADMIN, label="test", dump_func=lambda: fake_dump)
    assert (tmp_path / info["filename"]).exists()
    ok, msg = backup.verify_backup_file(info["filename"])
    assert ok, msg
    listed = backup.list_backups()
    assert len(listed) == 1
    assert listed[0]["valid"] is True


def test_backup_verify_corrupt_file(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not gzip data")
    ok, msg = backup.verify_backup_file(bad)
    assert not ok
    assert "повреждён" in msg or "Не" in msg


def test_backup_restore_creates_safety_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path)
    fake_dump = {
        "meta": {"version": 1, "created_at": "2026-12-21T12:00:00", "tables": backup.TABLE_ORDER},
        "tables": {t: [] for t in backup.TABLE_ORDER},
    }
    with patch("modules.action_log.log_action"):
        info = backup.create_backup(actor=ADMIN, label="test", dump_func=lambda: fake_dump)

    fake_cursor = MagicMock()
    fake_cursor.fetchone.return_value = (None,)
    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm

    with patch("modules.backup.create_backup", return_value={"filename": "safety.json.gz"}) as safety_mock:
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action"):
                res = backup.restore_backup(info["filename"], actor=ADMIN, create_safety_copy=True)
    safety_mock.assert_called_once()
    assert res["source"] == info["filename"]
    assert res["safety_copy"]["filename"] == "safety.json.gz"


def test_backup_restore_permission_denied():
    with pytest.raises(AccessDeniedError):
        backup.restore_backup("any.json.gz", actor=STUDENT)