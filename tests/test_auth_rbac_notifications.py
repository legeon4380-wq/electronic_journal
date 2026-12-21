from unittest.mock import MagicMock, patch

import pytest

from modules import auth, notifications
from storage.database import AccessDeniedError, ValidationError

ADMIN = {"id": 1, "username": "admin", "full_name": "Админ", "role": "admin", "is_active": True}
TEACHER = {"id": 2, "username": "teacher", "full_name": "Препод", "role": "teacher", "is_active": True}
STUDENT = {"id": 3, "username": "student", "full_name": "Студент", "role": "student", "is_active": True, "student_id": 10}


def test_password_hashing_and_verify():
    h = auth.hash_password("secret123")
    assert h != "secret123"
    assert h.startswith("pbkdf2_sha256$")
    assert auth.verify_password("secret123", h)
    assert not auth.verify_password("wrong", h)


def test_unique_username_conflict():
    with patch("storage.database.fetch_one", return_value={"id": 1}):
        with pytest.raises(auth.ConflictError, match="уже занят"):
            auth.create_user(ADMIN, "admin", "password1", "Дубликат", role="teacher")


def test_login_success():
    password_hash = auth.hash_password("admin123")
    row = {
        "id": 1, "username": "admin", "password_hash": password_hash,
        "full_name": "Админ", "email": None, "role": "admin",
        "is_active": True, "created_at": None, "last_login": None, "student_id": None,
    }
    with patch("storage.database.fetch_one", return_value=row):
        with patch("storage.database.execute") as execute_mock:
            with patch("modules.action_log.log_action"):
                user = auth.authenticate("admin", "admin123")
    assert user["username"] == "admin"
    assert user["role"] == "admin"
    execute_mock.assert_called_once()


def test_login_wrong_password():
    password_hash = auth.hash_password("admin123")
    row = {
        "id": 1, "username": "admin", "password_hash": password_hash,
        "full_name": "Админ", "email": None, "role": "admin",
        "is_active": True, "created_at": None, "last_login": None, "student_id": None,
    }
    with patch("storage.database.fetch_one", return_value=row):
        with patch("modules.action_log.log_action"):
            with pytest.raises(ValidationError, match="Неверный логин или пароль"):
                auth.authenticate("admin", "badpass")


def test_login_blocked_user():
    password_hash = auth.hash_password("admin123")
    row = {
        "id": 1, "username": "blocked", "password_hash": password_hash,
        "full_name": "Блок", "email": None, "role": "teacher",
        "is_active": False, "created_at": None, "last_login": None, "student_id": None,
    }
    with patch("storage.database.fetch_one", return_value=row):
        with patch("modules.action_log.log_action"):
            with pytest.raises(AccessDeniedError, match="заблокирована"):
                auth.authenticate("blocked", "admin123")


def test_student_cannot_manage_groups():
    with pytest.raises(AccessDeniedError):
        auth.require_permission(STUDENT, "manage_catalogs")


def test_teacher_cannot_create_user():
    with pytest.raises(AccessDeniedError):
        auth.require_permission(TEACHER, "manage_users")


def test_student_cannot_edit_grades():
    with pytest.raises(AccessDeniedError):
        auth.require_permission(STUDENT, "edit_grades")


def test_teacher_subject_access_only_own():
    subject_row = {"id": 5, "teacher_user_id": 2}
    with patch("storage.database.fetch_one", return_value=subject_row):
        auth.require_subject_access(TEACHER, 5, edit=True)
    with patch("storage.database.fetch_one", return_value={"id": 5, "teacher_user_id": 99}):
        with pytest.raises(AccessDeniedError):
            auth.require_subject_access(TEACHER, 5, edit=True)


def test_student_cannot_access_other_student():
    with pytest.raises(AccessDeniedError):
        auth.require_student_self(STUDENT, 11)


def test_last_active_admin_cannot_be_blocked():
    admin_row = {
        "id": 1, "username": "admin", "password_hash": "x", "full_name": "Админ",
        "email": None, "role": "admin", "is_active": True,
        "created_at": None, "last_login": None, "student_id": None,
    }
    with patch("storage.database.fetch_one", side_effect=[admin_row, {"c": 1}]):
        with pytest.raises(ValidationError, match="последнего активного администратора"):
            auth.set_user_active(ADMIN, 1, False)


def test_last_active_admin_cannot_be_demoted():
    admin_row = {
        "id": 1, "username": "admin", "password_hash": "x", "full_name": "Админ",
        "email": None, "role": "admin", "is_active": True,
        "created_at": None, "last_login": None, "student_id": None,
    }
    with patch("storage.database.fetch_one", side_effect=[admin_row, {"c": 1}]):
        with pytest.raises(ValidationError, match="последнего активного администратора"):
            auth.change_user_role(ADMIN, 1, "teacher")


def test_change_password_and_notify():
    password_hash = auth.hash_password("oldpass")
    row = {
        "id": 3, "username": "student", "password_hash": password_hash,
        "full_name": "Студент", "email": None, "role": "student",
        "is_active": True, "created_at": None, "last_login": None, "student_id": 10,
    }
    with patch("storage.database.fetch_one", return_value=row):
        with patch("storage.database.execute") as execute_mock:
            with patch("modules.action_log.log_action"):
                with patch("modules.notifications.notify_account_event") as notify_mock:
                    auth.change_password(STUDENT, "oldpass", "newpass1")
    execute_mock.assert_called_once()
    notify_mock.assert_called_once()


def test_notification_grade_created_and_unread_count():
    with patch("storage.database.execute_returning", return_value=101) as ret_mock:
        nid = notifications.notify_grade_saved(3, "Базы данных", 5, "П", 10)
    assert nid == 101
    ret_mock.assert_called_once()
    with patch("storage.database.fetch_one", return_value={"c": 3}):
        assert notifications.count_unread(3) == 3


def test_notification_at_risk_and_lesson_event():
    with patch("storage.database.execute_returning", return_value=202):
        nid1 = notifications.notify_at_risk(3, "БД", "взвешенный 2.5 < 3.00", 10)
    assert nid1 == 202
    with patch("storage.database.execute_returning", return_value=203):
        nid2 = notifications.notify_lesson_created(3, "БД", "2026-12-15", "Тема", 5)
    assert nid2 == 203


def test_mark_read_checks_ownership():
    with patch("storage.database.fetch_one", return_value=None):
        with pytest.raises(ValidationError, match="принадлежит другому"):
            notifications.mark_read(1, 999)


def test_mark_all_read():
    with patch("storage.database.execute", return_value=4) as execute_mock:
        count = notifications.mark_all_read(3)
    assert count == 4
    execute_mock.assert_called_once()


def test_notifications_list_filter_unread():
    with patch("storage.database.fetch_all", return_value=[]) as fetch_mock:
        df = notifications.list_notifications(3, unread_only=True)
    assert df.empty
    assert "is_read = FALSE" in fetch_mock.call_args[0][0]


def test_save_record_notifies_student_and_checks_at_risk():
    lesson = {"id": 1, "group_id": 1, "subject_id": 2}
    subject_access = {"id": 2, "teacher_user_id": 2}
    student = {"id": 10, "group_id": 1, "full_name": "Иванов", "user_id": 3}
    old_record = None
    subject_name = {"name": "БД"}

    fake_cursor = MagicMock()
    fake_cursor.fetchone.return_value = {"id": 55}

    cur_cm = MagicMock()
    cur_cm.__enter__.return_value = fake_cursor
    cur_cm.__exit__.return_value = False

    fake_conn = MagicMock()
    fake_conn.__enter__.return_value = fake_conn
    fake_conn.__exit__.return_value = False
    fake_conn.cursor.return_value = cur_cm

    with patch(
        "storage.database.fetch_one",
        side_effect=[lesson, subject_access, student, old_record, subject_name],
    ):
        with patch("storage.database.get_connection", return_value=fake_conn):
            with patch("modules.action_log.log_action"):
                with patch("modules.notifications.notify_grade_saved") as grade_mock:
                    with patch(
                        "modules.analytics.check_student_at_risk",
                        return_value=(True, "посещаемость 50%"),
                    ):
                        with patch("modules.notifications.notify_at_risk") as risk_mock:
                            from modules import catalog_manager

                            catalog_manager.save_record(1, 10, 4, "Н", actor=TEACHER)

    grade_mock.assert_called_once()
    risk_mock.assert_called_once()


def test_action_log_filter_by_user():
    with patch("storage.database.fetch_all", return_value=[]) as fetch_mock:
        from modules import action_log
        action_log.list_actions(username="admin", user_id=1)
    sql = fetch_mock.call_args[0][0]
    assert "username = %s" in sql
    assert "user_id = %s" in sql


def test_export_permission_denied_for_student():
    with pytest.raises(AccessDeniedError):
        auth.require_permission(STUDENT, "export_all")
