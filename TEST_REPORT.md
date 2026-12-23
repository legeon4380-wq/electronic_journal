# TEST_REPORT

## Окружение
- Python 3.12
- pytest 9.x
- PostgreSQL 18
- Запуск: `py -3.12 -m pytest`

## Результаты

| Тест | Что проверяет | Результат |
|---|---|---|
| test_weighted_uses_only_graded | Взвешенный балл по непустым оценкам | PASSED |
| test_empty_grades_protect_division | Защита от деления на 0 | PASSED |
| test_attendance_not_counted_when_unmarked | Неотмеченная посещаемость не считается присутствием | PASSED |
| test_attendance_only_marked_denominator | Деление только на отмеченные записи | PASSED |
| test_low_attendance_gives_nedop | Посещаемость < 60% → «Недоп.» | PASSED |
| test_low_weighted_gives_nedop | Взвешенный < 3.00 → «Недоп.» | PASSED |
| test_round_half_up_boundary | Округление 4.5 → 5 | PASSED |
| test_filter_by_period_with_strings | Фильтр периода со строками | PASSED |
| test_filter_by_period_with_date_objects | Фильтр периода с date | PASSED |
| test_kpi_period_filter | KPI за период | PASSED |
| test_group_summary_by_subject | Группировка по дисциплине | PASSED |
| test_distribution_counts | Распределение оценок | PASSED |
| test_bug_student_from_other_group_rejected | Студент не из группы занятия | PASSED |
| test_grade_out_of_range_rejected | Оценка 1 и 6 отклоняются | PASSED |
| test_attendance_validation_boundary | Статусы П/Н/У/Б | PASSED |
| test_course_boundary | Курс 1..6 | PASSED |
| test_weight_zero_rejected | Вес > 0 | PASSED |
| test_csv_parser_missing_columns | CSV без обязательных колонок | PASSED |
| test_csv_parser_empty_file | Пустой CSV | PASSED |
| test_password_hashing_and_verify | PBKDF2-хеширование | PASSED |
| test_unique_username_conflict | Уникальность логина | PASSED |
| test_login_success | Вход с корректными данными | PASSED |
| test_login_wrong_password | Неверный пароль | PASSED |
| test_login_blocked_user | Заблокированный пользователь | PASSED |
| test_student_cannot_manage_groups | RBAC: студент | PASSED |
| test_teacher_cannot_create_user | RBAC: преподаватель | PASSED |
| test_student_cannot_edit_grades | RBAC: оценки | PASSED |
| test_teacher_subject_access_only_own | Доступ преподавателя только к своим дисциплинам | PASSED |
| test_student_cannot_access_other_student | Персонализация | PASSED |
| test_last_active_admin_cannot_be_blocked | Защита последнего администратора | PASSED |
| test_last_active_admin_cannot_be_demoted | Защита от понижения роли | PASSED |
| test_change_password_and_notify | Смена пароля + уведомление | PASSED |
| test_notification_grade_created_and_unread_count | Уведомление об оценке, счётчик | PASSED |
| test_notification_at_risk_and_lesson_event | Уведомления о риске и занятии | PASSED |
| test_mark_read_checks_ownership | Проверка владельца уведомления | PASSED |
| test_mark_all_read | Отметка всех прочитанными | PASSED |
| test_notifications_list_filter_unread | Фильтр непрочитанных | PASSED |
| test_save_record_notifies_student_and_checks_at_risk | Уведомления при сохранении оценки | PASSED |
| test_action_log_filter_by_user | Фильтр журнала по пользователю | PASSED |
| test_export_permission_denied_for_student | Запрет экспорта студенту | PASSED |
| test_search_students_by_name | Поиск студента | PASSED |
| test_search_students_empty_result | Пустой результат | PASSED |
| test_search_students_multiple_filters | Несколько фильтров | PASSED |
| test_search_students_sort_desc | Сортировка по убыванию | PASSED |
| test_student_cannot_search_students | Запрет поиска студентов | PASSED |
| test_search_records_by_grade_range | Фильтр по оценкам | PASSED |
| test_search_records_by_date_range | Фильтр по датам | PASSED |
| test_search_records_empty | Пустой результат записей | PASSED |
| test_student_search_records_forced_to_self | Ограничение выборки студента | PASSED |
| test_teacher_search_records_filtered_by_teacher | Ограничение выборки преподавателя | PASSED |
| test_import_csv_valid | Импорт корректного CSV | PASSED |
| test_import_json_valid | Импорт корректного JSON | PASSED |
| test_import_xlsx_valid | Импорт корректного XLSX | PASSED |
| test_import_invalid_format | Неподдерживаемый формат | PASSED |
| test_import_missing_required_columns | Отсутствуют обязательные колонки | PASSED |
| test_import_missing_required_fields_row | Отсутствуют обязательные поля | PASSED |
| test_import_duplicate_and_reimport | Дубликаты и повторный импорт | PASSED |
| test_import_business_rule_unknown_group | Неизвестная группа | PASSED |
| test_import_permission_denied | Импорт без прав | PASSED |
| test_import_execute_and_second_import_no_duplicates | Повторный импорт без дублей | PASSED |
| test_bulk_save_records_success_and_invalid | Массовое сохранение с ошибками | PASSED |
| test_bulk_save_records_permission_denied | Массовое сохранение без прав | PASSED |
| test_bulk_transfer_students_success_and_errors | Массовый перевод | PASSED |
| test_bulk_transfer_permission_denied | Перевод без прав | PASSED |
| test_backup_create_and_verify | Создание и проверка копии | PASSED |
| test_backup_verify_corrupt_file | Проверка повреждённой копии | PASSED |
| test_backup_restore_creates_safety_copy | Восстановление со страховочной копией | PASSED |
| test_backup_restore_permission_denied | Восстановление без прав | PASSED |
| test_archive_student_success | Успешное архивирование студента | PASSED |
| test_archive_student_with_future_lessons_blocked | Запрет при занятиях в будущем | PASSED |
| test_archive_student_with_debts_blocked | Запрет при академических долгах | PASSED |
| test_archive_student_repeat_blocked | Повторное архивирование запрещено | PASSED |
| test_restore_student_success | Восстановление из архива | PASSED |
| test_restore_student_not_archived | Восстановление активного студента | PASSED |
| test_restore_student_group_missing | Конфликт при отсутствии группы | PASSED |
| test_archive_permission_denied | Архивирование без прав | PASSED |
| test_restore_permission_denied | Восстановление без прав | PASSED |
| test_archive_student_not_found | Несуществующий студент | PASSED |