from datetime import date
from unittest.mock import patch

import pandas as pd

from modules import search


SAMPLE_STUDENTS = [
    {"id": 1, "full_name": "Иванов И.И.", "student_card_num": "241001", "group_id": 1, "group_name": "ИСП-21", "course": 2, "admission_year": 2024},
    {"id": 2, "full_name": "Петров П.П.", "student_card_num": "241002", "group_id": 1, "group_name": "ИСП-21", "course": 2, "admission_year": 2024},
    {"id": 3, "full_name": "Сидорова А.А.", "student_card_num": "242001", "group_id": 2, "group_name": "ИСП-22", "course": 2, "admission_year": 2024},
]

SAMPLE_RECORDS = [
    {"id": 1, "student_name": "Иванов И.И.", "student_card_num": "241001", "group_name": "ИСП-21", "subject_name": "БД", "lesson_date": "2026-09-01", "topic": "Тема 1", "work_type_name": "Лекция", "weight": 1.0, "grade": 5, "attendance": "П"},
    {"id": 2, "student_name": "Петров П.П.", "student_card_num": "241002", "group_name": "ИСП-21", "subject_name": "БД", "lesson_date": "2026-09-01", "topic": "Тема 1", "work_type_name": "Лекция", "weight": 1.0, "grade": 3, "attendance": "Н"},
    {"id": 3, "student_name": "Сидорова А.А.", "student_card_num": "242001", "group_name": "ИСП-22", "subject_name": "Программирование", "lesson_date": "2026-10-15", "topic": "Тема 2", "work_type_name": "Лабораторная", "weight": 1.5, "grade": 4, "attendance": "П"},
]


def test_search_students_by_name():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_STUDENTS[0]]):
        df = search.search_students(search="Иванов")
        assert len(df) == 1
        assert df.iloc[0]["full_name"] == "Иванов И.И."


def test_search_students_empty_result():
    with patch("storage.database.fetch_all", return_value=[]):
        df = search.search_students(search="Несуществующий")
        assert df.empty


def test_search_students_multiple_filters():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_STUDENTS[0]]):
        df = search.search_students(search="Иванов", group_id=1, course=2, admission_year=2024)
        assert len(df) == 1


def test_search_students_sort_desc():
    with patch("storage.database.fetch_all", return_value=list(SAMPLE_STUDENTS)):
        df = search.search_students(sort_by="full_name", descending=True)
        assert df.iloc[0]["full_name"] == "Сидорова А.А."
        assert df.iloc[-1]["full_name"] == "Иванов И.И."


def test_search_records_by_grade_range():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_RECORDS[0]]):
        df = search.search_records(grade_min=4, grade_max=5)
        assert len(df) == 1
        assert df.iloc[0]["grade"] == 5


def test_search_records_by_date_range():
    with patch("storage.database.fetch_all", return_value=[SAMPLE_RECORDS[2]]):
        df = search.search_records(date_from=date(2026, 10, 1), date_to=date(2026, 12, 31))
        assert len(df) == 1
        assert df.iloc[0]["subject_name"] == "Программирование"


def test_search_records_empty():
    with patch("storage.database.fetch_all", return_value=[]):
        df = search.search_records(attendance="Б")
        assert df.empty