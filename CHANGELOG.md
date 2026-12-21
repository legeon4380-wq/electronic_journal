# CHANGELOG

## Итерация 4 — исправление бизнес-логики

### Исправленные ошибки

- **Посещаемость**: убрано `COALESCE(r.attendance, 'П')` из запросов `reporting.load_group_records` и `catalog_manager.get_journal_rows`. Незаполненные занятия (без записи в `records`) больше не считаются присутствием. `analytics.compute_summary` считает процент посещаемости только по записям с явно выставленным статусом: `attendance_pct = 100 * count(attendance='П') / count(attendance IS NOT NULL)`. При отсутствии отмеченной посещаемости — `None` («—» в UI).
- **История при смене группы**: `reporting.load_group_records` переведён с `JOIN lessons l ON l.group_id = s.group_id` на цепочку `students → records → lessons`. Оценки студента остаются видимыми в отчётах после перевода в другую группу. Аналогично `catalog_manager.get_journal_rows` показывает студента в журнале занятия, если он в группе занятия ИЛИ имеет запись за это занятие. `analytics.check_student_at_risk` также использует `records.student_id`.
- **График по дисциплинам**: `reporting.build_subject_chart` теперь принимает уже отфильтрованный по периоду `records_df`, а не делает собственный SQL-запрос без учёта дат. В `app.py` вызов изменён на `reporting.build_subject_chart(filtered)`.
- **Транзакции**: `catalog_manager.save_record` разделён на валидацию (read-only) и атомарную транзакцию `_save_record_tx`, в которой выполняются UPSERT в `records` и запись в `action_log`. При ошибке записи в журнал откатывается и сохранение оценки. Аналогично атомарно обёрнуты операции CRUD в `catalog_manager` (группы, студенты, дисциплины, типы работ, занятия).
- **Учётки, роли, уведомления**: модули `modules/auth.py`, `modules/notifications.py` и раздел «Администрирование» в `app.py` реализованы. Действия логируются с `username`/`user_id` из сессии, а не от `system`; fallback `system` только для системных операций (seed, миграции, автоматические уведомления).
- **Период в аналитике**: `analytics.filter_by_period` приведён к устойчивой работе с датами через `pd.to_datetime(..., errors="coerce")` — устраняет `TypeError` при сравнении строки с `date`.
- **Документация**: `.gitignore`, `CHANGELOG.md`, `TEST_REPORT.md` заполнены.

### Тесты

- Обновлены тесты `test_analytics.py`, `test_storage_and_logic.py`, `test_auth_rbac_notifications.py`.
- Добавлены проверки: посещаемость без отметки, смена группы студента, атомарность сохранения оценки, период в графике по дисциплинам.