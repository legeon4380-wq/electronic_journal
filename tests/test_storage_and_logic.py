from unittest.mock import patch

import pytest

from modules import catalog_manager
from storage.database import ValidationError


def test_bug_student_from_other_group_rejected():
    lesson = {"id": 10, "group_id": 1}
    student = {"id": 20, "group_id": 2}
    with patch("storage.database.fetch_one", side_effect=[lesson, student]):
        with patch("storage.database.execute") as execute_mock:
            with pytest.raises(ValidationError, match="не принадлежит группе"):
                catalog_manager.save_record(10, 20, 5, "П")
            execute_mock.assert_not_called()


def test_grade_out_of_range_rejected():
    with pytest.raises(ValidationError, match="2\\.\\.5"):
        catalog_manager.validate_grade(6)
    with pytest.raises(ValidationError, match="2\\.\\.5"):
        catalog_manager.validate_grade(1)


def test_grade_none_allowed():
    assert catalog_manager.validate_grade(None) is None
    assert catalog_manager.validate_grade("") is None


def test_attendance_validation_boundary():
    assert catalog_manager.validate_attendance("п") == "П"
    assert catalog_manager.validate_attendance("Б") == "Б"
    with pytest.raises(ValidationError):
        catalog_manager.validate_attendance("X")


def test_course_boundary():
    assert catalog_manager.validate_course(1) == 1
    assert catalog_manager.validate_course(6) == 6
    with pytest.raises(ValidationError):
        catalog_manager.validate_course(0)
    with pytest.raises(ValidationError):
        catalog_manager.validate_course(7)


def test_weight_zero_rejected():
    with pytest.raises(ValidationError):
        catalog_manager.validate_weight(0)


def test_csv_parser_missing_columns():
    bad_csv = "name,card\nИванов,123\n"
    with pytest.raises(ValidationError, match="отсутствуют колонки"):
        catalog_manager.parse_students_csv(bad_csv)


def test_csv_parser_empty_file():
    with pytest.raises(ValidationError, match="пустой"):
        catalog_manager.parse_students_csv(b"")