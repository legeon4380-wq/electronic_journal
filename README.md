# Электронный журнал успеваемости

Веб-приложение для учёта успеваемости и посещаемости студентов.
Стек: Python 3.12, Streamlit, PostgreSQL, pandas, Matplotlib, pytest.

---

## 1. Что понадобится

- Windows 10/11 (или Linux/macOS)
- Python **3.12 (64-bit)**
- PostgreSQL (16, 17 или 18)
- Git (для работы с репозиторием)

Проверить версии:

```powershell
py -3.12 --version
Get-Service *postgres*
Test-NetConnection localhost -Port 5432
```

---

## 2. Клонировать проект

```powershell
cd E:\
git clone https://github.com/legeon4380-wq/electronic_journal.git
cd electronic_journal
```

Если репозиторий уже есть — просто перейти в папку:

```powershell
cd E:\electronic_journal
```

---

## 3. Установить зависимости Python

```powershell
py -3.12 -m pip install --upgrade pip
py -3.12 -m pip install -r requirements.txt
```

Проверка:

```powershell
py -3.12 -c "import streamlit, psycopg2, pandas, matplotlib, openpyxl, pytest; print('deps OK')"
```

Ожидается: `deps OK`.

---

## 4. Настроить PostgreSQL

### 4.1. Установить PostgreSQL

Скачать установщик: https://www.postgresql.org/download/windows/

При установке задать:
- **Пароль пользователя `postgres`**: `0000` (или запомнить свой)
- **Порт**: `5432`

Проверка службы:

```powershell
Get-Service *postgres*
Test-NetConnection localhost -Port 5432
```

Служба должна быть `Running`, а `TcpTestSucceeded` — `True`.
Если остановлена (PowerShell от администратора):

```powershell
Start-Service postgresql-x64-18
```

### 4.2. Задать переменные окружения

В PowerShell:

```powershell
$env:EJ_DB = "jornal"
$env:EJ_USER = "postgres"
$env:EJ_PASSWORD = "0000"
```

> Если пароль `postgres` другой — замени `0000` на свой.

### 4.3. Создать базу и таблицы

```powershell
cd E:\electronic_journal
py -3.12 storage\init_fix.py
py -3.12 storage\apply_migration.py
```

- `init_fix.py` — автоматически создаёт БД `jornal`, таблицы и пользователей по умолчанию.
- `apply_migration.py` — применяет миграции `storage/migration_v*.sql` (поля архивирования и др.).

Ожидается:

```text
База данных создана автоматически
DB ready
Применяю migration_v2.sql
Применяю migration_v3.sql
Миграции применены
```

---

## 5. Запустить приложение

```powershell
cd E:\electronic_journal
$env:EJ_DB = "jornal"
$env:EJ_USER = "postgres"
$env:EJ_PASSWORD = "0000"
py -3.12 -m streamlit run app.py
```

В консоли:

```text
Local URL: http://localhost:8501
```

Открой в браузере: **http://localhost:8501**

---

## 6. Первый вход

На экране входа:

1. Нажать **«Создать пользователей по умолчанию»**.
2. Войти под одной из учётных записей:

| Логин | Пароль | Роль | Доступ |
|---|---|---|---|
| `admin` | `admin123` | Администратор | Все разделы |
| `teacher` | `teacher123` | Преподаватель | Свои дисциплины, массовые операции по своим дисциплинам |
| `student` | `student123` | Студент | Только свои оценки, статистика, ведомость |

3. В левом меню (под admin) нажать **«Заполнить демо-данными (30+ записей)»** — появятся группы, студенты, дисциплины, занятия, оценки.

---

## 7. Разделы приложения

### Под `admin`

- **Журнал** — оценки и посещаемость по занятиям, создание занятий.
- **Поиск** — поиск и фильтрация студентов/записей, чекбокс «Показывать архивных», сортировка, экспорт CSV/XLSX.
- **Статистика** — KPI за период, 4 графика, группировка.
- **Ведомости** — итоговая сводка, экспорт CSV.
- **Импорт данных** — загрузка CSV/XLSX/JSON с предпросмотром и отчётом об ошибках.
- **Массовые операции** — массовое сохранение оценок и массовый перевод студентов.
- **Резервные копии** — создание, проверка и восстановление `.json.gz` с SHA-256.
- **Архив студентов** — архивирование/восстановление, просмотр архивных, поиск по состоянию.
- **Администрирование** — пользователи, роли, блокировка, активность.
- **Журнал действий** — история операций с фильтрами.
- **Уведомления** — внутренние уведомления, счётчик непрочитанных.
- **Профиль** — редактирование ФИО/email и смена пароля.

### Под `teacher`

Журнал, Поиск, Статистика, Ведомости, Массовые операции (только по своим дисциплинам), Уведомления, Профиль.

### Под `student`

Журнал (свои записи), Статистика (своя), Ведомости (своя), Уведомления, Профиль.

---

## 8. Бизнес-правила и ограничения

- Оценка — целое число от 2 до 5 или пусто (`NULL`).
- Посещаемость — `П` (присутствовал), `Н`, `У`, `Б`. Отсутствие отметки — `NULL`, не считается присутствием.
- При сохранении оценки проверяется, что студент принадлежит группе занятия.
- Внешние ключи на исторические данные — `ON DELETE RESTRICT` (нельзя удалить группу/дисциплину/студента с историей).
- Пароли хранятся в виде PBKDF2-HMAC-SHA256 (соль + 120 000 итераций).
- Итог ведомости: «Недоп.» при взвешенном < 3.00 или посещаемости < 60%; иначе `ROUND_HALF_UP(взвешенный)` в [2..5].
- Архив студентов:
  - нельзя архивировать при наличии занятий в будущем;
  - нельзя архивировать при академических долгах (оценка < 3);
  - повторное архивирование запрещено;
  - восстановление невозможно, если группа студента отсутствует;
  - архивные не отображаются в основных списках и не участвуют в новых операциях;
  - история оценок сохраняется.
- Импорт данных:
  - обязательные поля: `full_name`, `student_card_num`, `group_name` (или `group_id`);
  - дубликаты по номеру зачётки отклоняются;
  - повторная загрузка не создаёт дубликатов.
- Резервная копия: `.json.gz` + `.sha256`; перед восстановлением автоматически создаётся страховочная копия `pre_restore`.

---

## 9. Запуск тестов

```powershell
cd E:\electronic_journal
py -3.12 -m pytest
```

Ожидается **67 passed**. Подробные результаты — в `TEST_REPORT.md`.

---

## 10. Структура проекта

```text
electronic_journal/
├── app.py                      # Streamlit-интерфейс
├── requirements.txt
├── pytest.ini
├── .gitignore
├── README.md
├── CHANGELOG.md
├── TEST_REPORT.md
├── storage/
│   ├── database.py             # подключение к PostgreSQL, запросы
│   ├── init_fix.py             # создание БД и базовых таблиц/пользователей
│   ├── apply_migration.py      # применяет все migration_*.sql
│   ├── jornal_bda.sql          # полный дамп схемы
│   ├── migration_v2.sql        # users, notifications, action_log.user_id
│   └── migration_v3.sql        # students: is_archived, archived_at, archived_by
├── modules/
│   ├── action_log.py           # журнал действий
│   ├── analytics.py            # расчёт среднего/взвешенного/посещаемости/KPI
│   ├── archive.py              # архивирование и восстановление студентов
│   ├── auth.py                 # аутентификация, роли, RBAC
│   ├── backup.py               # резервные копии и восстановление
│   ├── bulk_ops.py             # массовые операции
│   ├── catalog_manager.py      # справочники и журнал
│   ├── importer.py             # импорт CSV/XLSX/JSON
│   ├── notifications.py        # уведомления
│   ├── reporting.py            # графики и экспорт
│   └── search.py               # поиск и фильтрация
├── tests/
│   ├── test_analytics.py
│   ├── test_archive.py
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
    └── ACCESS_MATRIX.md
```

---

## 11. Частые проблемы

### `No suitable Python runtime found`
Лаунчер `py` не видит 3.12. Проверь:

```powershell
py -0p
```

Если в списке есть Python 3.12 (64-bit) с путём, где реально лежит `python.exe`, — запускай через полный путь:

```powershell
$py = "C:\Users\<user>\AppData\Local\Programs\Python\Python312\python.exe"
& $py -m streamlit run app.py
```

### `ModuleNotFoundError: No module named 'pandas'`
Пакеты установлены не в тот Python. Установи для конкретного 3.12:

```powershell
py -3.12 -m pip install -r requirements.txt
```

### `UnicodeDecodeError` при подключении к PostgreSQL
Сообщение libpq пришло в CP1251. Обычно значит: служба не запущена, неверный пароль `postgres` или неверное имя БД. Проверь:

```powershell
Get-Service *postgres*
Test-NetConnection localhost -Port 5432
```

### `столбец s.is_archived не существует`
Миграция `migration_v3.sql` не применилась (была пустой или с BOM). Применить:

```powershell
py -3.12 storage\apply_migration.py
```

Если файл `migration_v3.sql` пустой — создать заново (содержимое — в разделе 4.3 и в репозитории).

### `from __future__ imports must occur at the beginning of the file`
В `modules/auth.py` (или другом модуле) перед `from __future__ import annotations` есть другие строки. Первая строка файла должна быть строго `from __future__ import annotations`.

### Предупреждения `use_container_width` / `install skills`
Это deprecation-уведомления Streamlit 1.68 — на работу не влияют, можно игнорировать.

---

## 12. Обновление схемы БД

Если появляются новые миграции:

1. Создать `storage/migration_vN.sql` (только SQL, без BOM, кириллицу лучше избегать).
2. Применить:

```powershell
$env:EJ_DB = "jornal"
$env:EJ_USER = "postgres"
$env:EJ_PASSWORD = "0000"
py -3.12 storage\apply_migration.py
```

---

## 13. Полезные команды Git

```powershell
git status
git add .
git commit -m "комментарий"
git push -u origin main
```

Если push ругается `403 denied to <другой_аккаунт>` — сбрось сохранённые учётные данные GitHub:

```powershell
"protocol=https`nhost=github.com`n" | git credential reject
```

или вручную: `Win+R` → `control /keymgr` → **Учётные данные Windows** → удалить всё с `git:https://github.com`. При следующем push введи логин `legeon4380-wq` и Personal Access Token (не обычный пароль).
