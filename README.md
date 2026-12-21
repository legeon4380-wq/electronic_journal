# Электронный журнал успеваемости

## Назначение проекта

Веб-приложение для учёта успеваемости и посещаемости студентов: справочники групп, студентов, дисциплин, типов работ, занятия, оценки, автоматический расчёт показателей, поиск с фильтрацией, аналитика с графиками, экспорт в CSV/XLSX, журнал действий.

## Технологический стек

- Python 3.12
- Streamlit
- PostgreSQL 18
- psycopg2-binary
- pandas
- Matplotlib
- openpyxl
- pytest

## Структура проекта

```text
electronic_journal/
├── app.py
├── requirements.txt
├── pytest.ini
├── .gitignore
├── README.md
├── CHANGELOG.md
├── TEST_REPORT.md
├── storage/
│   ├── __init__.py
│   ├── database.py
│   └── jornal_bda.sql
├── modules/
│   ├── __init__.py
│   ├── action_log.py
│   ├── catalog_manager.py
│   ├── analytics.py
│   ├── reporting.py
│   └── search.py
├── tests/
│   ├── __init__.py
│   ├── test_analytics.py
│   ├── test_storage_and_logic.py
│   └── test_search_and_log.py
└── docs/
    └── screenshots/