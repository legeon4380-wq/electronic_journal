# CHANGELOG

## Итерация 6 — архивирование студентов

- Добавлены поля `students.is_archived`, `students.archived_at`, `students.archived_by` (`storage/migration_v3.sql`).
- Создан `modules/archive.py`: `archive_student`, `restore_student`, проверки `check_can_archive`, `check_can_restore`.
- Бизнес-ограничения: нельзя архивировать при наличии занятий в будущем или академических долгов; повторная архивация запрещена; восстановление невозможно без группы.
- `catalog_manager.list_students` получил параметр `state` (active/archived/all); `get_journal_rows` исключает архивных без записей; `save_record` и `update_student` запрещают действия с архивными.
- `search.search_students` получил фильтр `state`; `reporting.load_group_records` — `include_archived`.
- В интерфейс добавлен раздел «Архив студентов» (admin), чекбокс «Показывать архивных» в поиске.
- Действия `archive` / `restore` пишутся в журнал действий с пользователем и временем.
- Добавлены тесты `tests/test_archive.py` (10 тестов).

## Итерация 5 — импорт, массовые операции, резервное копирование

- Создан `modules/importer.py`: импорт CSV/XLSX/JSON, проверка структуры, обязательных полей, дубликатов, бизнес-правил, предпросмотр, отчёт об ошибках, защита от повторного импорта.
- Создан `modules/bulk_ops.py`: массовое выставление оценок/посещаемости и массовый перевод студентов между группами с проверкой прав и бизнес-правил; SAVEPOINT на каждую запись.
- Создан `modules/backup.py`: резервное копирование всех таблиц в `.json.gz`, SHA-256, список копий, проверка структуры и ссылочной целостности, восстановление со страховочной копией.
- В `app.py` добавлены разделы «Импорт данных», «Массовые операции», «Резервные копии».
- Добавлены примеры файлов в `examples/` и тесты `tests/test_import_bulk_backup.py`.

## Итерация 4 — исправление бизнес-логики

- Посещаемость: убран `COALESCE(r.attendance, 'П')`; незаполненные занятия не считаются присутствием.
- Смена группы: `load_group_records` использует `records.student_id`, история сохраняется.
- График по дисциплинам: `build_subject_chart` принимает отфильтрованный по периоду DataFrame.
- Транзакции: `save_record` и `action_log` в одной транзакции через `_save_record_tx`.
- Добавлены `modules/auth.py`, `modules/notifications.py`, админ-панель и уведомления в `app.py`; действия пишутся от имени пользователя.
- `filter_by_period` работает с датами через `pd.to_datetime`.
- `.gitignore`, `CHANGELOG.md`, `TEST_REPORT.md` заполнены.

## Итерация 3 — пользователи, роли, уведомления, админ-панель

- Таблица `users`: логин (`username` UNIQUE), `password_hash` (PBKDF2-HMAC-SHA256), ФИО, email, роль (`admin`/`teacher`/`student`), `is_active`, `created_at`, `last_login`.
- Модуль `modules/auth.py`: вход, выход, создание пользователей, уникальность логина, смена профиля и пароля, блокировка/разблокировка, смена роли, удаление, защита последнего активного администратора.
- Персонализация данных: `students.user_id` и `subjects.teacher_user_id`.
- Модуль `modules/notifications.py` и таблица `notifications`: события `grade_assigned`, `at_risk`, `lesson_created`, `account_security`.
- Административная панель в `app.py`.
- Журнал действий расширен полем `user_id`.