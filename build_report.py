#!/usr/bin/env python3
"""
build_report.py — генерирует полный отчёт по УП.01 в .docx
со встроенными скриншотами из docs/screenshots/.

Запуск:
    py -3.12 build_report.py
    py -3.12 build_report.py --no-screens
    py -3.12 build_report.py --output custom_name.docx
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    import subprocess
    print("Устанавливаю python-docx...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-docx"])
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement


PROJECT_DIR = Path(__file__).resolve().parent
SCREENSHOTS_DIR = PROJECT_DIR / "docs" / "screenshots"
DEFAULT_OUTPUT = PROJECT_DIR / "Otchet_UP01_Elektronnyj_zhurnal.docx"

REPORT_TITLE = "ОТЧЁТ ПО УЧЕБНОЙ ПРАКТИКЕ (УП.01)"
REPORT_TOPIC = "Тема индивидуального проекта: «Электронный журнал успеваемости»"
REPORT_STAGES = "Этапы жизненного цикла: Проблема → Требования → Проектирование"


SCREENS = [
    ("8.1. Экран входа в систему", "01_login.png", [
        "Назначение: авторизация пользователя, создание базовых учётных записей.",
        "Доступ: все пользователи.",
        "Элементы: поля «Логин», «Пароль», кнопка «Войти», кнопка «Создать пользователей по умолчанию».",
        "Логика: проверка пароля PBKDF2, отказ заблокированным, запись входа в журнал действий.",
    ]),
    ("8.2. Боковая панель и управление справочниками", "02_sidebar_catalogs.png", [
        "Назначение: навигация и CRUD справочников.",
        "Доступ: управление справочниками — только admin.",
        "Элементы: меню разделов, блок управления группами, студентами, дисциплинами, типами работ.",
        "Логика: валидация курса, семестра, веса; запрет удаления связанных записей (ON DELETE RESTRICT).",
    ]),
    ("8.3. Раздел «Журнал»", "03_journal.png", [
        "Назначение: ведение оценок и посещаемости по занятиям.",
        "Доступ: admin и teacher (свои дисциплины); student — только просмотр своих записей.",
        "Элементы: выбор группы и дисциплины, создание занятия, таблица статусов и оценок, кнопка сохранения.",
        "Логика: оценка 2–5 или пусто; статусы П/Н/У/Б; проверка группы студента; сохранение оценки и журнала в одной транзакции.",
    ]),
    ("8.4. Раздел «Поиск, фильтрация и сортировка»", "04_search.png", [
        "Назначение: поиск студентов и записей журнала.",
        "Доступ: admin, teacher (ограничение по дисциплинам/группам), student (только свои записи).",
        "Элементы: вкладки «Студенты» и «Записи», фильтры, сортировка, сброс, счётчик найденного, экспорт CSV/XLSX.",
        "Логика: комбинация фильтров, сортировка по возрастанию/убыванию, проверка прав.",
    ]),
    ("8.5. Раздел «Статистика и аналитика»", "05_statistics.png", [
        "Назначение: показатели за период и графики.",
        "Доступ: admin, teacher (свои дисциплины), student (только своя статистика).",
        "Элементы: выбор периода, карточки KPI, 4 графика, группировка, экспорт отчёта.",
        "Логика: фильтрация по датам, ROUND_HALF_UP, итог «Недоп.» при взвешенном < 3.00 или посещаемости < 60%.",
    ]),
    ("8.6. Раздел «Ведомости»", "06_statements.png", [
        "Назначение: итоговая сводная ведомость и экспорт.",
        "Доступ: admin, teacher, student (с ограничением выборки).",
        "Элементы: выбор группы и семестра, таблица итогов, кнопка «Скачать ведомость в CSV».",
        "Логика: группа берётся из занятия (история сохраняется при смене группы), экспорт в utf-8-sig.",
    ]),
    ("8.7. Раздел «Импорт данных»", "07_import.png", [
        "Назначение: массовый импорт студентов из CSV/XLSX/JSON.",
        "Доступ: только admin.",
        "Элементы: загрузчик файла, предпросмотр, сводка valid/invalid, таблица ошибок, подтверждение импорта.",
        "Логика: проверка колонок, дубликатов и групп; импорт только валидных строк; повторная загрузка не создаёт дубликатов.",
    ]),
    ("8.8. Раздел «Массовые операции»", "08_bulk_ops.png", [
        "Назначение: операции сразу над несколькими объектами.",
        "Доступ: массовое сохранение оценок — admin/teacher; перевод студентов — admin.",
        "Элементы: таблица с чекбоксами «Выбрать», счётчик выбранных, подтверждение, отчёт об ошибках.",
        "Логика: SAVEPOINT на каждую запись, частичное выполнение, запись результатов в журнал действий.",
    ]),
    ("8.9. Раздел «Резервные копии»", "09_backups.png", [
        "Назначение: создание, проверка и восстановление резервных копий.",
        "Доступ: только admin.",
        "Элементы: кнопка создания, список копий, проверка корректности, подтверждение восстановления.",
        "Логика: .json.gz + SHA-256, проверка структуры и ссылочной целостности, страховочная копия перед восстановлением.",
    ]),
    ("8.10. Раздел «Администрирование»", "10_admin_panel.png", [
        "Назначение: управление учётными записями.",
        "Доступ: только admin.",
        "Элементы: статистика пользователей, форма создания, поиск, смена роли, блокировка, удаление, активность.",
        "Логика: уникальность логина, запрет привязки к занятому студенту, защита последнего активного администратора.",
    ]),
    ("8.11. Раздел «Журнал действий»", "11_action_log.png", [
        "Назначение: история значимых операций.",
        "Доступ: только admin.",
        "Элементы: фильтры по действию, объекту, результату, пользователю, датам; таблица и экспорт CSV.",
        "Логика: хранение user_id/username и old/new values в JSONB.",
    ]),
    ("8.12. Раздел «Уведомления»", "12_notifications.png", [
        "Назначение: внутренние уведомления пользователя.",
        "Доступ: все авторизованные (только свои).",
        "Элементы: счётчик непрочитанных, кнопка «Отметить все», таблица, отметка конкретного уведомления.",
        "Логика: события grade_assigned, at_risk, lesson_created, account_security.",
    ]),
    ("8.13. Раздел «Личный профиль»", "13_profile.png", [
        "Назначение: редактирование профиля и смена пароля.",
        "Доступ: все авторизованные.",
        "Элементы: форма ФИО/email, форма смены пароля.",
        "Логика: проверка старого пароля, минимальная длина нового, уведомление и запись в журнал действий.",
    ]),
]


# ---------- утилиты ----------

def set_cell_shading(cell, color_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color_hex)
    tcPr.append(shd)


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        run = p.add_run(str(h))
        run.bold = True
        run.font.size = Pt(10)
        set_cell_shading(hdr[i], "D9E2F3")
    for row_data in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row_data):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(str(val))
            run.font.size = Pt(10)
    doc.add_paragraph()
    return table


def add_bullets(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def add_numbered(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Number")


def add_screenshot(doc, filename: str, caption: str, with_screens: bool = True) -> None:
    img = SCREENSHOTS_DIR / filename
    if with_screens and img.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        try:
            run.add_picture(str(img), width=Cm(15.5))
        except Exception as err:
            err_p = doc.add_paragraph(f"[ Не удалось вставить {filename}: {err} ]")
            err_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap = doc.add_paragraph(caption)
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in cap.runs:
            r.italic = True
            r.font.size = Pt(10)
    else:
        table = doc.add_table(rows=1, cols=1)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        row = table.rows[0]
        row.height = Cm(7.5)
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        cell = table.cell(0, 0)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(f"[ МЕСТО ДЛЯ СКРИНШОТА: {filename} ]\n{caption}")
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
        doc.add_paragraph()


def page_break(doc):
    doc.add_page_break()


# ---------- секции ----------

def build_title(doc):
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(REPORT_TITLE)
    r.bold = True
    r.font.size = Pt(18)

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(REPORT_TOPIC).font.size = Pt(14)

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(REPORT_STAGES).font.size = Pt(12)

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"Дата составления: {date.today().strftime('%d.%m.%Y')}").font.size = Pt(11)

    page_break(doc)


def build_section1(doc):
    doc.add_heading("1. Анализ предметной области", level=1)
    doc.add_heading("1.1. Описание проблемы и целевая аудитория", level=2)
    p = doc.add_paragraph()
    p.add_run("Проблема:").bold = True
    add_bullets(doc, [
        "Учёт успеваемости и посещаемости ведётся в разрозненных таблицах Excel или бумажных журналах.",
        "Ручной расчёт среднего и взвешенного балла приводит к ошибкам.",
        "Дублирование данных, потеря истории изменений.",
        "Сложности при быстром формировании сводных ведомостей и аналитики.",
    ])
    p = doc.add_paragraph()
    p.add_run("Целевая аудитория:").bold = True
    add_bullets(doc, [
        "Преподаватели — ведение журналов по своим дисциплинам, выставление оценок с учётом веса работ, отметка посещаемости.",
        "Кураторы и методисты — контроль успеваемости групп, формирование сводных ведомостей.",
        "Администраторы системы — управление справочниками (группы, студенты, дисциплины, импорт).",
    ])
    doc.add_heading("1.2. Сравнение с аналогами", level=2)
    add_table(doc,
        ["Решение", "Плюсы", "Минусы в рамках нашей задачи"],
        [
            ["Excel / Google Таблицы", "Привычный интерфейс, гибкость формул", "Нет целостности данных, неудобно сводить данные по десяткам групп"],
            ["Moodle / LMS", "Мощный функционал, тесты, хранение материалов", "Избыточно сложно для локального учёта, долгое развёртывание"],
            ["Коммерческие ЭЖД", "Готовая инфраструктура, доступ для родителей и студентов", "Закрытый код, платная подписка, жёсткие рамки весов оценок"],
            ["Разрабатываемая система (Streamlit + PostgreSQL)", "Быстрый веб-интерфейс, надёжная БД, гибкий расчёт, автономность, экспорт CSV", "Требует базового администрирования сервера и БД"],
        ],
    )
    page_break(doc)


def build_section2(doc):
    doc.add_heading("2. Требования к системе", level=1)
    doc.add_heading("2.1. Функциональные требования", level=2)
    add_numbered(doc, [
        "Создание, редактирование и удаление учебных групп.",
        "Добавление студентов вручную и массовый импорт из CSV/XLSX/JSON.",
        "Создание и редактирование списка учебных дисциплин с привязкой преподавателя.",
        "Настройка справочника типов работ с указанием весового коэффициента.",
        "Создание занятий (колонок журнала) с указанием даты, темы и типа работы.",
        "Выставление и редактирование оценок по 5-балльной шкале или NULL.",
        "Фиксация статуса посещаемости (П, Н, У, Б). Отсутствие отметки — NULL.",
        "Автоматический расчёт среднего и взвешенного балла.",
        "Построение визуальной аналитики (графики, распределение оценок, посещаемость).",
        "Формирование и экспорт сводной ведомости в CSV.",
        "Поиск, фильтрация и сортировка студентов и записей.",
        "Экспорт данных в CSV/XLSX.",
        "Журнал действий (дата, действие, объект, пользователь, old/new).",
        "Аутентификация, роли (admin/teacher/student), разграничение прав.",
        "Административная панель: пользователи, роли, блокировка, активность.",
        "Внутренние уведомления (оценки, риск, занятия, безопасность аккаунта).",
        "Импорт студентов из внешнего файла с проверкой формата и дубликатов.",
        "Массовые операции: сохранение оценок и перевод студентов между группами.",
        "Резервное копирование и восстановление данных.",
        "Проверка принадлежности студента группе занятия при выставлении оценки.",
    ])
    doc.add_heading("2.2. Нефункциональные требования", level=2)
    add_numbered(doc, [
        "Надёжное хранение всех данных в PostgreSQL при перезапуске.",
        "Отказоустойчивость: корректная обработка неверного ввода и битых файлов.",
        "Производительность: формирование сводной ведомости и графиков ≤ 2 сек.",
        "Целостность: запрет удаления группы/дисциплины с историческими данными (ON DELETE RESTRICT).",
        "Экспорт CSV в кодировке utf-8-sig для корректного открытия в Excel.",
        "Согласованность данных: при сохранении оценки student.group_id = lesson.group_id.",
        "Пароли хранятся в виде PBKDF2-HMAC-SHA256 хешей.",
        "Проверка прав роли выполняется на уровне бизнес-логики, а не только скрытием кнопок.",
    ])
    page_break(doc)


def build_section3(doc):
    doc.add_heading("3. Критерии приёмки ключевых функций", level=1)
    criteria = [
        ("Импорт списка студентов", "Загружен валидный CSV/XLSX/JSON → студенты добавлены; при ошибке — сообщение, БД не изменена."),
        ("Создание занятия", "Выбраны группа, дисциплина, дата, тип → колонка появилась; без обязательных полей — блокировка."),
        ("Выставление оценки и посещаемости", "Оценка 2..5 и статус П/Н/У/Б → данные сохранены; при 6 или -1 — отказ."),
        ("Расчёт взвешенного балла", "Пустые ячейки не учитываются; нет оценок → «—» без деления на ноль."),
        ("Экспорт сводной ведомости", "Кнопка «Скачать CSV» → файл с ФИО, средним, взвешенным, посещаемостью; нет студентов — экспорт недоступен."),
    ]
    for title, text in criteria:
        p = doc.add_paragraph()
        p.add_run(title + ": ").bold = True
        p.add_run(text)
    page_break(doc)


def build_section4(doc):
    doc.add_heading("4. Выбор стека и планирование MVP", level=1)
    doc.add_heading("4.1. Обоснование технологического стека", level=2)
    add_bullets(doc, [
        "Python 3.12 — высокий уровень абстракции, быстрая разработка, богатая экосистема.",
        "PostgreSQL — реляционная СУБД с целостностью и транзакционностью.",
        "pandas, Matplotlib — табличные расчёты и визуализация.",
        "Streamlit — быстрый интерактивный веб-интерфейс на чистом Python.",
        "psycopg2-binary, openpyxl, pytest, Git.",
    ])
    doc.add_heading("4.2. Объём MVP и дальнейшее развитие", level=2)
    add_bullets(doc, [
        "MVP: справочники, журнал оценок и посещаемости, расчёт среднего и взвешенного балла, графики, экспорт CSV.",
        "После MVP: роли и права, уведомления, админ-панель, импорт, массовые операции, резервные копии.",
    ])
    p = doc.add_paragraph()
    p.add_run("Политика изменения веса типа работы. ").bold = True
    p.add_run("В рамках MVP аналитика использует актуальное значение work_types.weight; изменение веса в справочнике влияет на уже выставленные оценки. Веса задаются до начала семестра. При необходимости исторической фиксации добавляется поле lessons.weight_snapshot.")
    page_break(doc)


def build_section5(doc):
    doc.add_heading("5. Архитектура и проектирование", level=1)
    doc.add_heading("5.1. Декомпозиция на модули", level=2)
    add_numbered(doc, [
        "database.py — подключение к PostgreSQL, параметризованные запросы, транзакции.",
        "catalog_manager.py — управление группами, студентами, дисциплинами, типами работ, занятиями.",
        "analytics.py — расчёт среднего, взвешенного балла, посещаемости, KPI.",
        "reporting.py — графики Matplotlib, экспорт CSV/XLSX.",
        "auth.py — аутентификация, роли, разграничение прав.",
        "notifications.py — внутренние уведомления.",
        "action_log.py — журнал действий.",
        "importer.py — импорт CSV/XLSX/JSON.",
        "bulk_ops.py — массовые операции.",
        "backup.py — резервные копии и восстановление.",
        "app.py — интерфейс Streamlit и навигация.",
    ])
    p = doc.add_paragraph()
    p.add_run("Взаимодействие модулей: ").bold = True
    p.add_run("app.py → catalog_manager / analytics / reporting / auth / importer / bulk_ops / backup → database → PostgreSQL.")

    doc.add_heading("5.2. Модель предметной области", level=2)
    add_table(doc,
        ["Таблица", "Поля", "Ключи и ограничения", "Назначение"],
        [
            ["groups", "id, name, course, admission_year", "PK id; UNIQUE name; CHECK course 1..6", "Учебные группы"],
            ["users", "id, username, password_hash, full_name, email, role, is_active, created_at, last_login", "PK id; UNIQUE username; role IN (admin,teacher,student)", "Учётные записи"],
            ["students", "id, group_id, full_name, student_card_num, user_id", "PK id; FK group_id, user_id", "Студенты"],
            ["subjects", "id, name, semester, teacher_name, teacher_user_id", "PK id; FK teacher_user_id", "Дисциплины"],
            ["work_types", "id, name, weight", "PK id; CHECK weight > 0", "Типы работ"],
            ["lessons", "id, group_id, subject_id, work_type_id, lesson_date, topic", "PK id; FK", "Занятия"],
            ["records", "id, lesson_id, student_id, grade, attendance", "PK id; UNIQUE(lesson_id, student_id)", "Оценки и посещаемость"],
            ["action_log", "id, created_at, action_type, object_type, object_id, result, username, user_id, old_values, new_values", "PK id", "Журнал действий"],
            ["notifications", "id, user_id, title, message, event_type, is_read, created_at", "PK id; FK user_id", "Уведомления"],
        ],
    )
    p = doc.add_paragraph()
    p.add_run("Правило целостности: ").bold = True
    p.add_run("для пары (lesson_id, student_id) — только одна запись в records; все внешние ключи на исторические данные — ON DELETE RESTRICT. Каскадное удаление оценок запрещено.")

    doc.add_heading("5.3. Блок-схемы ключевых операций", level=2)
    add_bullets(doc, [
        "Алгоритм расчёта взвешенного балла (с защитой от деления на ноль).",
        "Алгоритм выставления оценки (с проверкой существования студента/занятия, принадлежности группе, валидацией оценки и статуса).",
        "Файл Block_schem.drawio приложен отдельно.",
    ])

    doc.add_heading("5.4. Макеты интерфейса и правила ведомости", level=2)
    p = doc.add_paragraph()
    p.add_run("Правила округления и итога ведомости:").bold = True
    add_bullets(doc, [
        "Средний балл — mean(grade) по непустым оценкам, ROUND_HALF_UP, 2 знака.",
        "Взвешенный балл — Σ(grade×weight) / Σ(weight), ROUND_HALF_UP, 2 знака. Пустые не учитываются.",
        "Посещаемость — 100 × count(attendance='П') / count(отмеченных записей). При отсутствии отметок — «—».",
        "Итог — «Недоп.» при взвешенном < 3.00 или посещаемости < 60%; иначе ROUND_HALF_UP(взвешенный) в диапазоне 2..5.",
    ])
    page_break(doc)


def build_section6(doc):
    doc.add_heading("6. Структура проекта и план разработки", level=1)
    doc.add_heading("6.1. Файловая структура", level=2)
    structure = """electronic_journal/
├── app.py
├── requirements.txt
├── pytest.ini
├── .gitignore
├── README.md
├── CHANGELOG.md
├── TEST_REPORT.md
├── storage/
│   ├── database.py
│   ├── jornal_bda.sql
│   ├── migration_v2.sql
│   └── apply_migration.py
├── modules/
│   ├── action_log.py
│   ├── analytics.py
│   ├── auth.py
│   ├── backup.py
│   ├── bulk_ops.py
│   ├── catalog_manager.py
│   ├── importer.py
│   ├── notifications.py
│   ├── reporting.py
│   └── search.py
├── tests/
│   ├── test_analytics.py
│   ├── test_auth_rbac_notifications.py
│   ├── test_import_bulk_backup.py
│   ├── test_search_and_log.py
│   └── test_storage_and_logic.py
├── examples/
│   ├── generate_examples.py
│   ├── students_valid.csv
│   ├── students_invalid.csv
│   └── students_valid.json
└── docs/
    ├── ACCESS_MATRIX.md
    └── screenshots/"""
    p = doc.add_paragraph()
    run = p.add_run(structure)
    run.font.name = "Consolas"
    run.font.size = Pt(9)

    doc.add_heading("6.2. План разработки", level=2)
    add_numbered(doc, [
        "День 1: анализ предметной области, требования, критерии приёмки.",
        "День 2: БД и хранилище, init_db.sql, database.py.",
        "День 3: бизнес-логика (catalog_manager, analytics), юнит-тесты.",
        "День 4: интерфейс и отчётность (app.py, reporting.py).",
        "День 5: роли, права, уведомления, админ-панель.",
        "День 6: импорт, массовые операции, резервные копии.",
        "День 7: тестирование, исправление замечаний, документация.",
    ])
    page_break(doc)


def build_section7(doc):
    doc.add_heading("7. Тестирование", level=1)
    doc.add_paragraph(
        "Автоматизированные тесты реализованы с помощью pytest. Покрыты: "
        "расчёт баллов, фильтрация по периоду, валидация ввода, разграничение прав, "
        "уведомления, поиск, импорт, массовые операции, резервное копирование. "
        "Подробные результаты — в файле TEST_REPORT.md."
    )
    add_table(doc,
        ["Группа тестов", "Покрытие"],
        [
            ["test_analytics.py", "Средний/взвешенный балл, посещаемость, период, распределение"],
            ["test_storage_and_logic.py", "Валидация, ошибки ввода, принадлежность группе"],
            ["test_auth_rbac_notifications.py", "Хеширование, вход, RBAC, уведомления"],
            ["test_search_and_log.py", "Поиск, фильтры, ограничения по ролям"],
            ["test_import_bulk_backup.py", "Импорт, массовые операции, резервные копии"],
        ],
    )
    page_break(doc)


def build_section8(doc, with_screens: bool = True):
    doc.add_heading("8. Пользовательский интерфейс и описание экранов", level=1)
    doc.add_paragraph(
        "Приложение реализовано на Streamlit и работает в браузере. Навигация — через "
        "левую боковую панель; состав меню зависит от роли. Ниже приведены все экраны "
        "с описанием назначения, доступа, элементов и бизнес-логики."
    )
    for title, filename, lines in SCREENS:
        doc.add_heading(title, level=2)
        add_bullets(doc, lines)
        add_screenshot(doc, filename, title, with_screens=with_screens)


def build_section9(doc):
    doc.add_heading("9. Чек-лист самопроверки", level=1)
    add_bullets(doc, [
        "Все функциональные требования решают проблему ручного учёта и ошибок расчёта.",
        "Обработка ошибок: некорректный ввод, пустые файлы, деление на ноль, нарушение FK.",
        "Модули разделены по зонам ответственности.",
        "Все FK на историю — ON DELETE RESTRICT.",
        "Алгоритм оценки проверяет student.group_id == lesson.group_id.",
        "Посещаемость без отметки не считается присутствием.",
        "Оценка и запись в журнал действий — в одной транзакции.",
        "Смена группы студента не скрывает историю оценок (группа берётся из занятия).",
        "Учётные записи, роли, уведомления, админ-панель, импорт, массовые операции, резервные копии реализованы.",
        "Действия в журнале пишутся от имени пользователя сессии.",
        "TEST_REPORT.md, CHANGELOG.md, README.md заполнены.",
        "Скриншоты интерфейса встроены в раздел 8.",
    ])


# ---------- сборка ----------

def build_report(output: Path, with_screens: bool = True) -> Path:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    build_title(doc)
    build_section1(doc)
    build_section2(doc)
    build_section3(doc)
    build_section4(doc)
    build_section5(doc)
    build_section6(doc)
    build_section7(doc)
    build_section8(doc, with_screens=with_screens)
    build_section9(doc)

    output.parent.mkdir(parents=True, exist_ok=True)

    if output.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = output.with_name(f"{output.stem}.{ts}.bak{output.suffix}")
        shutil.copy2(output, backup)
        print(f"Резервная копия: {backup.name}")

    doc.save(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация полного отчёта .docx")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT),
                        help="Путь для сохранения .docx")
    parser.add_argument("--no-screens", action="store_true",
                        help="Не вставлять скриншоты (рамки-заглушки)")
    args = parser.parse_args()

    out = build_report(Path(args.output), with_screens=not args.no_screens)

    found = list(SCREENSHOTS_DIR.glob("*.png")) if SCREENSHOTS_DIR.exists() else []
    print(f"Отчёт создан: {out}")
    print(f"Скриншотов найдено в {SCREENSHOTS_DIR}: {len(found)}")
    if args.no_screens:
        print("Режим --no-screens: вместо изображений оставлены заглушки.")


if __name__ == "__main__":
    main()