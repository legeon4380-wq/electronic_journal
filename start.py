"""
Запуск проекта с выбором действия:
  1 — обычный запуск приложения (Streamlit)
  2 — сформировать/обновить отчёт (раздел 8 со скриншотами)
  3 — и отчёт, и запуск приложения
  0 — выйти

Запуск:
  py -3.12 start.py
  py -3.12 start.py --app       (сразу приложение)
  py -3.12 start.py --report    (сразу отчёт)
  py -3.12 start.py --both      (отчёт + приложение)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
REPORT_CANDIDATES = [
    PROJECT_DIR / "Otchet_UP01_Elektronnyj_zhurnal.docx",
    PROJECT_DIR / "docs" / "Otchet_UP01_Elektronnyj_zhurnal.docx",
]
SHOTS_DIR = PROJECT_DIR / "docs" / "screenshots"
SECTION_TITLE = "8. Пользовательский интерфейс и описание экранов"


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


def find_report() -> Path | None:
    for path in REPORT_CANDIDATES:
        if path.exists():
            return path
    return None


def build_report() -> None:
    try:
        from docx import Document
        from docx.shared import Cm, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE
    except ImportError:
        print("Устанавливаю python-docx...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "python-docx"])
        from docx import Document
        from docx.shared import Cm, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE

    report = find_report()
    if report is None:
        print("Отчёт .docx не найден. Проверь пути:")
        for p in REPORT_CANDIDATES:
            print(f"  {p}")
        return

    backup = report.with_suffix(report.suffix + ".bak_screens")
    if not backup.exists():
        backup.write_bytes(report.read_bytes())

    doc = Document(report)

    # Удаляем старый раздел 8, если он есть
    body = doc.element.body
    removing = False
    to_remove = []
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            texts = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t"))
            if texts.strip().startswith("8. Пользовательский интерфейс"):
                removing = True
                to_remove.append(child)
                continue
            if removing and (texts.strip().startswith("9.") or texts.strip().startswith("7.")):
                removing = False
                continue
        if removing:
            to_remove.append(child)
    for el in to_remove:
        el.getparent().remove(el)

    doc.add_page_break()
    doc.add_heading(SECTION_TITLE, level=1)
    doc.add_paragraph(
        "Ниже приведены экраны приложения. Для каждого экрана указаны назначение, "
        "доступ по ролям, элементы интерфейса и реализованная бизнес-логика."
    )

    inserted = 0
    placeholders = 0
    for title, filename, lines in SCREENS:
        doc.add_heading(title, level=2)
        for line in lines:
            doc.add_paragraph(line, style="List Bullet")

        table = doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.style = "Table Grid"
        row = table.rows[0]
        row.height = Cm(7.5)
        row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        cell = table.cell(0, 0)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        img_path = SHOTS_DIR / filename
        if img_path.exists():
            try:
                run = p.add_run()
                run.add_picture(str(img_path), width=Cm(15))
                cap = cell.add_paragraph(title)
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in cap.runs:
                    r.font.size = Pt(10)
                inserted += 1
            except Exception as err:
                run = p.add_run(f"[ МЕСТО ДЛЯ СКРИНШОТА: {filename} ]\n{title}\n(ошибка: {err})")
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
                placeholders += 1
        else:
            run = p.add_run(f"[ МЕСТО ДЛЯ СКРИНШОТА: {filename} ]\n{title}")
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
            placeholders += 1

        doc.add_paragraph()

    doc.save(report)
    print(f"Раздел «{SECTION_TITLE}» записан в {report.name}")
    print(f"Скриншотов вставлено: {inserted}, рамок-заглушек: {placeholders}")


def run_app() -> None:
    env = os.environ.copy()
    env.setdefault("EJ_DB", "jornal")
    env.setdefault("EJ_USER", "postgres")
    env.setdefault("EJ_PASSWORD", "0000")
    subprocess.call(
        [sys.executable, "-m", "streamlit", "run", "app.py"],
        cwd=str(PROJECT_DIR),
        env=env,
    )


def ask_choice() -> str:
    print()
    print("Выберите действие:")
    print("  1 — обычный запуск приложения (Streamlit)")
    print("  2 — сформировать/обновить отчёт (раздел 8)")
    print("  3 — отчёт + запуск приложения")
    print("  0 — выход")
    return (input("Ваш выбор [0/1/2/3] (по умолчанию 1): ").strip() or "1")


def main() -> None:
    parser = argparse.ArgumentParser(description="Запуск проекта")
    parser.add_argument("--app", action="store_true", help="Сразу запустить приложение")
    parser.add_argument("--report", action="store_true", help="Сразу сформировать отчёт")
    parser.add_argument("--both", action="store_true", help="Отчёт и приложение")
    args = parser.parse_args()

    if args.app:
        run_app()
        return
    if args.report:
        build_report()
        return
    if args.both:
        build_report()
        run_app()
        return

    choice = ask_choice()
    if choice == "0":
        print("Выход.")
        return
    if choice == "1":
        run_app()
        return
    if choice == "2":
        build_report()
        return
    if choice == "3":
        build_report()
        run_app()
        return
    print("Неизвестный выбор, запускаю приложение.")
    run_app()


if __name__ == "__main__":
    main()