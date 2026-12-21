from datetime import date
from unittest.mock import patch

import pytest

from modules import search
from storage.database import AccessDeniedError

SAMPLE_STUDENTS = [
    {"id": 1, "full_name": "Иванов И.И.", "student_card_num": "241001", "group_id": 1, "group_name": "ИСП-21", "course": 2, "admission_year": 2024},
    {"id": 2, "full_name": "Петров П.П.", "student_card_num": "241002", "group_id": 1, "group_name": "ИСП-21", "course": 2, "admission_year": 2024},
    {"id": 3, "full_name": "Сидорова А.А.", "student_card_num": "242001", "group_id": 2, "group_name": "ИСП-22", "course": 2, "admission_year": 2024},
]

SAMPLE_RECORDS = [
    {"id": 1, "student_id": 1, "student_name": "Иванов И.И.", "student_card_num": "241001", "group_name": "ИСП-21", "subject_name": "БД", "subject_id": 1, "lesson_date": "2026-09-01", "topic": "Тема 1", "work_type_name": "Лекция", "weight": 1.0, "grade": 5, "attendance": "П"},
    {"id": 2, "student_id": 2, "student_name": "Петров П.П.", "student_card_num": "241002", "group_name": "ИСП-21", "subject_name": "БД", "subject_id": 1, "lesson_date": "2026-09-01", "topic": "Тема 1", "work_type_name": "Лекция", "weight": 1.0, "grade": 3, "attendance": "Н"},
    {"id": 3, "student_id": 3, "student_name": "Сидорова А.А.", "student_card_num": "242001", "group_name": "ИСП-22", "subject_name": "Программирование", "subject_id": 2, "lesson_date": "2026-10-15", "topic": "Тема 2", "work_type_name": "Лабораторная", "weight": 1.5, "grade": 4, "attendance": "П"},
]

ADMIN = {"id": 1, "username": "admin", "role": "admin", "is_active": True}
TEACHER = {"id": 2, "username": "teacher", "role": "teacher", "is_active": True}
STUDENT = {"id": 3, "username": "student", "role": "student", "is_active": True, "student_id": 1}


def test_search_students_by_name():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_STUDENTS[0]]):
        df = search.search_students(search="Иванов", actor=ADMIN)
        assert len(df) == 1
        assert df.iloc[0]["full_name"] == "Иванов И.И."


def test_search_students_empty_result():
    with patch("storage.database.fetch_all", return_value=[]):
        df = search.search_students(search="Несуществующий", actor=ADMIN)
        assert df.empty


def test_search_students_multiple_filters():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_STUDENTS[0]]):
        df = search.search_students(search="Иванов", group_id=1, course=2, admission_year=2024, actor=ADMIN)
        assert len(df) == 1


def test_search_students_sort_desc():
    with patch("storage.database.fetch_all", return_value=list(SAMPLE_STUDENTS)):
        df = search.search_students(sort_by="full_name", descending=True, actor=ADMIN)
        assert df.iloc[0]["full_name"] == "Сидорова А.А."
        assert df.iloc[-1]["full_name"] == "Иванов И.И."


def test_student_cannot_search_students():
    with pytest.raises(AccessDeniedError):
        search.search_students(actor=STUDENT)


def test_search_records_by_grade_range():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_RECORDS[0]]):
        df = search.search_records(grade_min=4, grade_max=5, actor=ADMIN)
        assert len(df) == 1
        assert df.iloc[0]["grade"] == 5


def test_search_records_by_date_range():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_RECORDS[2]]):
        df = search.search_records(date_from=date(2026, 10, 1), date_to=date(2026, 12, 31), actor=ADMIN)
        assert len(df) == 1
        assert df.iloc[0]["subject_name"] == "Программирование"


def test_search_records_empty():
    with patch("storage.database.fetch_all", return_value=[]):
        df = search.search_records(attendance="Б", actor=ADMIN)
        assert df.empty


def test_student_search_records_forced_to_self():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_RECORDS[0]]) as fetch_mock:
        search.search_records(actor=STUDENT)
    sql = fetch_mock.call_args[0][0]
    params = fetch_mock.call_args[0][1]
    assert "r.student_id = %s" in sql
    assert 1 in params


def test_teacher_search_records_filtered_by_teacher():
    with patch("storage.database.fetch_all", return_value=[]) as fetch_mock:
        search.search_records(actor=TEACHER)
    sql = fetch_mock.call_args[0][0]
    params = fetch_mock.call_args[0][1]
    assert "sub.teacher_user_id = %s" in sql
    assert 2 in params