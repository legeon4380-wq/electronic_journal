from unittest.mock import MagicMock, patch

import pytest

from modules import archive
from storage.database import (
    AccessDeniedError,
    ConflictError,
    NotFoundError,
    ValidationError,
)

ADMIN = {"id": 1, "username": "admin", "full_name": "Админ", "role": "admin", "is_active": True}
TEACHER = {"id": 2, "username": "teacher", "full_name": "Препод", "role": "teacher", "is_active": True}
STUDENT = {"id": 3, "username": "student", "full_name": "Студент", "role": "student", "is_active": True, "student_id": 10}


def _fake_conn():
    fake_cursor = MagicMock()
    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm
    return fake_conn, fake_cursor


def test_archive_student_success():
    student = {"id": 10, "group_id": 1, "full_name": "Иванов", "is_archived": False}
    future = {"c": 0}
    debts = {"c": 0}
    fake_conn, _ = _fake_conn()
    with patch("storage.database.fetch_one", side_effect=[student, future, debts]):
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action") as log_mock:
                archive.archive_student(10, actor=ADMIN)
    log_mock.assert_called_once()
    args, kwargs = log_mock.call_args
    assert args[0] == "archive"
    assert args[1] == "student"


def test_archive_student_with_future_lessons_blocked():
    student = {"id": 10, "group_id": 1, "full_name": "Иванов", "is_archived": False}
    future = {"c": 2}
    with patch("storage.database.fetch_one", side_effect=[student, future]):
        with pytest.raises(ValidationError, match="занятия в будущем"):
            archive.archive_student(10, actor=ADMIN)


def test_archive_student_with_debts_blocked():
    student = {"id": 10, "group_id": 1, "full_name": "Иванов", "is_archived": False}
    future = {"c": 0}
    debts = {"c": 1}
    with patch("storage.database.fetch_one", side_effect=[student, future, debts]):
        with pytest.raises(ValidationError, match="академические долги"):
            archive.archive_student(10, actor=ADMIN)


def test_archive_student_repeat_blocked():
    student = {"id": 10, "group_id": 1, "full_name": "Иванов", "is_archived": True}
    with patch("storage.database.fetch_one", return_value=student):
        with pytest.raises(ValidationError, match="уже находится в архиве"):
            archive.archive_student(10, actor=ADMIN)


def test_restore_student_success():
    student = {"id": 10, "group_id": 1, "is_archived": True}
    group = {"id": 1}
    fake_conn, _ = _fake_conn()
    with patch("storage.database.fetch_one", side_effect=[student, group]):
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action") as log_mock:
                archive.restore_student(10, actor=ADMIN)
    log_mock.assert_called_once()
    args, kwargs = log_mock.call_args
    assert args[0] == "restore"


def test_restore_student_not_archived():
    student = {"id": 10, "group_id": 1, "is_archived": False}
    with patch("storage.database.fetch_one", return_value=student):
        with pytest.raises(ValidationError, match="не находится в архиве"):
            archive.restore_student(10, actor=ADMIN)


def test_restore_student_group_missing():
    student = {"id": 10, "group_id": 1, "is_archived": True}
    with patch("storage.database.fetch_one", side_effect=[student, None]):
        with pytest.raises(ConflictError, match="группа студента не найдена"):
            archive.restore_student(10, actor=ADMIN)


def test_archive_permission_denied():
    with pytest.raises(AccessDeniedError):
        archive.archive_student(10, actor=TEACHER)


def test_restore_permission_denied():
    with pytest.raises(AccessDeniedError):
        archive.restore_student(10, actor=STUDENT)


def test_archive_student_not_found():
    with patch("storage.database.fetch_one", return_value=None):
        with pytest.raises(NotFoundError):
            archive.archive_student(999, actor=ADMIN)