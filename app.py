from __future__ import annotations

from datetime import date

import os
import sys

import pandas as pd
import streamlit as st

from modules import action_log, analytics, catalog_manager, reporting, search
from storage.database import AppError, ConflictError, StorageError, ValidationError

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

st.set_page_config(page_title="Электронный журнал успеваемости", layout="wide")


def init_state():
    if "message" not in st.session_state:
        st.session_state["message"] = None


def show_message():
    msg = st.session_state.get("message")
    if not msg:
        return
    kind, text = msg
    if kind == "success":
        st.success(text)
    elif kind == "warning":
        st.warning(text)
    else:
        st.error(text)
    st.session_state["message"] = None


def set_message(kind: str, text: str):
    st.session_state["message"] = (kind, text)


def select_group(label="Группа", key=None) -> int | None:
    groups = catalog_manager.list_groups()
    if not groups:
        st.info("Группы ещё не созданы. Создайте группу в разделе управления.")
        return None
    options = {f"{g['name']} ({g['course']} курс)": g["id"] for g in groups}
    selected = st.selectbox(label, list(options.keys()), key=key)
    return options[selected]


def select_subject(label="Дисциплина", key=None) -> int | None:
    subjects = catalog_manager.list_subjects()
    if not subjects:
        st.info("Дисциплины ещё не созданы.")
        return None
    options = {f"{s['name']} ({s['semester']} сем.)": s["id"] for s in subjects}
    selected = st.selectbox(label, list(options.keys()), key=key)
    return options[selected]


def render_catalog_management():
    with st.sidebar.expander("Управление справочниками"):
        st.subheader("Группа")
        with st.form("create_group_form"):
            name = st.text_input("Название группы", key="cg_name")
            course = st.number_input("Курс", min_value=1, max_value=6, value=1, key="cg_course")
            year = st.number_input("Год поступления", min_value=2000, max_value=2100, value=2024, key="cg_year")
            if st.form_submit_button("Создать группу"):
                try:
                    catalog_manager.create_group(name, course, year)
                    set_message("success", "Группа создана")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

        groups = catalog_manager.list_groups()
        if groups:
            group_options = {f"{g['name']} (id={g['id']})": g for g in groups}
            selected_group_label = st.selectbox("Редактировать/удалить группу", list(group_options.keys()), key="mg_select")
            selected_group = group_options[selected_group_label]
            with st.form("edit_group_form"):
                new_name = st.text_input("Новое название", value=selected_group["name"], key="mg_name")
                new_course = st.number_input("Новый курс", min_value=1, max_value=6, value=int(selected_group["course"]), key="mg_course")
                new_year = st.number_input("Новый год поступления", min_value=2000, max_value=2100, value=int(selected_group["admission_year"]), key="mg_year")
                if st.form_submit_button("Сохранить группу"):
                    try:
                        catalog_manager.update_group(selected_group["id"], new_name, new_course, new_year)
                        set_message("success", "Группа обновлена")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
            if st.checkbox("Подтверждаю удаление группы", key="confirm_del_group"):
                if st.button("Удалить группу", key="delete_group_btn"):
                    try:
                        catalog_manager.delete_group(selected_group["id"])
                        set_message("success", "Группа удалена")
                        st.rerun()
                    except ConflictError as error:
                        st.error(f"Удаление запрещено: {error}")
                    except AppError as error:
                        st.error(str(error))

        st.subheader("Студент")
        if groups:
            group_id = select_group("Группа для студента", key="s_group")
            with st.form("create_student_form"):
                full_name = st.text_input("ФИО студента", key="cs_name")
                card = st.text_input("Номер зачётки", key="cs_card")
                if st.form_submit_button("Добавить студента"):
                    try:
                        catalog_manager.create_student(group_id, full_name, card)
                        set_message("success", "Студент добавлен")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
            uploaded = st.file_uploader("Импорт студентов из CSV", type=["csv"], key="csv_up")
            if uploaded is not None and st.button("Загрузить CSV"):
                try:
                    count = catalog_manager.import_students_csv(group_id, uploaded.read())
                    set_message("success", f"Импортировано студентов: {count}")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

        st.subheader("Дисциплина")
        with st.form("create_subject_form"):
            sub_name = st.text_input("Название дисциплины", key="csub_name")
            sub_semester = st.number_input("Семестр", min_value=1, max_value=12, value=1, key="csub_sem")
            sub_teacher = st.text_input("Преподаватель", key="csub_teacher")
            if st.form_submit_button("Создать дисциплину"):
                try:
                    catalog_manager.create_subject(sub_name, sub_semester, sub_teacher)
                    set_message("success", "Дисциплина создана")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

        st.subheader("Тип работы")
        with st.form("create_work_type_form"):
            wt_name = st.text_input("Название типа работы", key="cwt_name")
            wt_weight = st.number_input("Вес", min_value=0.1, max_value=10.0, value=1.0, step=0.1, key="cwt_weight")
            if st.form_submit_button("Создать тип работы"):
                try:
                    catalog_manager.create_work_type(wt_name, wt_weight)
                    set_message("success", "Тип работы создан")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))


def render_journal():
    st.title("Электронный журнал успеваемости")
    group_id = select_group("Группа", key="j_group")
    if group_id is None:
        return
    subject_id = select_subject("Дисциплина", key="j_subject")
    if subject_id is None:
        return

    lessons = catalog_manager.list_lessons(group_id, subject_id)
    with st.expander("Создать занятие"):
        work_types = catalog_manager.list_work_types()
        if not work_types:
            st.info("Сначала создайте тип работы в разделе управления справочниками.")
        else:
            wt_options = {f"{wt['name']} (вес {wt['weight']})": wt["id"] for wt in work_types}
            with st.form("create_lesson_form"):
                lesson_date = st.date_input("Дата занятия", value=date.today())
                topic = st.text_input("Тема занятия")
                wt_label = st.selectbox("Тип работы", list(wt_options.keys()))
                if st.form_submit_button("Добавить занятие"):
                    try:
                        catalog_manager.create_lesson(group_id, subject_id, wt_options[wt_label], lesson_date, topic)
                        set_message("success", "Занятие создано")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))

    if not lessons:
        st.warning("Для выбранной группы и дисциплины ещё нет занятий.")
        return

    lesson_options = {
        f"{l['lesson_date']} — {l['topic']} [{l['work_type_name']}, вес {l['weight']}]": l["id"]
        for l in lessons
    }
    selected_lesson_label = st.selectbox("Занятие", list(lesson_options.keys()), key="j_lesson")
    lesson_id = lesson_options[selected_lesson_label]

    rows = catalog_manager.get_journal_rows(lesson_id)
    if not rows:
        st.warning("В группе нет студентов.")
        return

    df = pd.DataFrame(rows)
    df = df.rename(
        columns={"full_name": "ФИО Студента", "attendance": "Статус", "grade": "Оценка", "weight": "Вес"}
    )
    df["Оценка"] = df["Оценка"].astype("Int64")
    st.caption("Вес берётся из актуального справочника типов работ. Оценка: 2..5 или пусто. Статус: П, Н, У, Б.")
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        disabled=["ФИО Студента", "Вес"],
        column_config={
            "Статус": st.column_config.SelectboxColumn(options=["П", "Н", "У", "Б"], required=True),
            "Оценка": st.column_config.NumberColumn(min_value=2, max_value=5, step=1, help="Пусто = нет оценки"),
        },
        key=f"journal_editor_{lesson_id}",
    )

    if st.button("Сохранить изменения в БД"):
        errors = []
        saved = 0
        for idx, row in edited.iterrows():
            student_id = int(df.loc[idx, "student_id"])
            grade_value = row["Оценка"]
            grade_value = None if pd.isna(grade_value) else int(grade_value)
            attendance = str(row["Статус"])
            try:
                catalog_manager.save_record(lesson_id, student_id, grade_value, attendance)
                saved += 1
            except AppError as error:
                errors.append(f"{row['ФИО Студента']}: {error}")
        if errors:
            st.error("Ошибки сохранения:\n" + "\n".join(errors))
        else:
            set_message("success", f"Сохранено записей: {saved}")
            st.rerun()


def render_search():
    st.title("Поиск, фильтрация и сортировка")
    tab1, tab2 = st.tabs(["Студенты", "Записи (оценки)"])

    with tab1:
        st.subheader("Поиск студентов")
        with st.form("student_search_form"):
            col1, col2, col3 = st.columns(3)
            search_text = col1.text_input("Поиск (ФИО, зачётка, группа)", key="ss_search")
            groups = catalog_manager.list_groups()
            group_options = {f"{g['name']}": g["id"] for g in groups}
            group_label = col2.selectbox("Группа", ["Все"] + list(group_options.keys()), key="ss_group")
            course = col3.number_input("Курс", min_value=0, max_value=6, value=0, key="ss_course")
            col4, col5, col6 = st.columns(3)
            year = col4.number_input("Год поступления", min_value=0, max_value=2100, value=0, key="ss_year")
            sort_label = col5.selectbox("Сортировка по", list(search.STUDENT_SORT_FIELDS.keys()), key="ss_sort")
            direction = col6.selectbox("Порядок", ["По возрастанию", "По убыванию"], key="ss_dir")
            submitted = st.form_submit_button("Применить")
            reset = st.form_submit_button("Сбросить фильтры")
            if reset:
                for k in ["ss_search", "ss_group", "ss_course", "ss_year", "ss_sort", "ss_dir"]:
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()

        if submitted or any(k in st.session_state for k in ["ss_search", "ss_group", "ss_course", "ss_year"]):
            group_id = group_options.get(group_label) if group_label != "Все" else None
            df = search.search_students(
                search=st.session_state.get("ss_search") or None,
                group_id=group_id,
                course=st.session_state.get("ss_course") or None,
                admission_year=st.session_state.get("ss_year") or None,
                sort_by=search.STUDENT_SORT_FIELDS.get(st.session_state.get("ss_sort", "ФИО"), "full_name"),
                descending=st.session_state.get("ss_dir") == "По убыванию",
            )
        else:
            df = search.search_students(sort_by="full_name")

        st.write(f"Найдено записей: **{len(df)}**")
        if df.empty:
            st.info("Результаты поиска отсутствуют. Измените параметры фильтрации.")
        else:
            display = df.drop(columns=["id", "group_id"], errors="ignore")
            display = display.rename(columns={
                "full_name": "ФИО", "student_card_num": "Номер зачётки",
                "group_name": "Группа", "course": "Курс", "admission_year": "Год поступления",
            })
            st.dataframe(display, use_container_width=True, hide_index=True)
            col1, col2 = st.columns(2)
            try:
                col1.download_button(
                    "Экспорт CSV",
                    data=reporting.export_students(df, "csv"),
                    file_name="students.csv",
                    mime="text/csv; charset=utf-8",
                )
                col2.download_button(
                    "Экспорт XLSX",
                    data=reporting.export_students(df, "xlsx"),
                    file_name="students.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except ValidationError as error:
                st.error(str(error))

    with tab2:
        st.subheader("Поиск записей (оценок)")
        with st.form("record_search_form"):
            col1, col2, col3, col4 = st.columns(4)
            search_text = col1.text_input("Поиск (студент, дисциплина, тема)", key="rs_search")
            groups = catalog_manager.list_groups()
            group_options = {g["name"]: g["id"] for g in groups}
            group_label = col2.selectbox("Группа", ["Все"] + list(group_options.keys()), key="rs_group")
            subjects = catalog_manager.list_subjects()
            subject_options = {s["name"]: s["id"] for s in subjects}
            subject_label = col3.selectbox("Дисциплина", ["Все"] + list(subject_options.keys()), key="rs_subject")
            attendance_label = col4.selectbox("Посещаемость", ["Все", "П", "Н", "У", "Б"], key="rs_attendance")
            col5, col6, col7, col8 = st.columns(4)
            date_from = col5.date_input("Дата от", value=date(2026, 1, 1), key="rs_date_from")
            date_to = col6.date_input("Дата до", value=date(2026, 12, 31), key="rs_date_to")
            grade_min = col7.number_input("Оценка от", min_value=0, max_value=5, value=0, key="rs_grade_min")
            grade_max = col8.number_input("Оценка до", min_value=0, max_value=5, value=5, key="rs_grade_max")
            col9, col10 = st.columns(2)
            sort_label = col9.selectbox("Сортировка по", list(search.RECORD_SORT_FIELDS.keys()), key="rs_sort")
            direction = col10.selectbox("Порядок", ["По возрастанию", "По убыванию"], key="rs_dir")
            submitted = st.form_submit_button("Применить")
            reset = st.form_submit_button("Сбросить фильтры")
            if reset:
                for k in ["rs_search", "rs_group", "rs_subject", "rs_attendance",
                          "rs_date_from", "rs_date_to", "rs_grade_min", "rs_grade_max",
                          "rs_sort", "rs_dir"]:
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()

        group_id = group_options.get(group_label) if group_label != "Все" else None
        subject_id = subject_options.get(subject_label) if subject_label != "Все" else None
        attendance = None if attendance_label == "Все" else attendance_label
        df = search.search_records(
            search=st.session_state.get("rs_search") or None,
            group_id=group_id,
            subject_id=subject_id,
            date_from=st.session_state.get("rs_date_from"),
            date_to=st.session_state.get("rs_date_to"),
            grade_min=st.session_state.get("rs_grade_min") or None,
            grade_max=st.session_state.get("rs_grade_max") if st.session_state.get("rs_grade_max") < 5 else None,
            attendance=attendance,
            sort_by=search.RECORD_SORT_FIELDS.get(st.session_state.get("rs_sort", "Дата занятия"), "lesson_date"),
            descending=st.session_state.get("rs_dir") == "По убыванию",
        )

        st.write(f"Найдено записей: **{len(df)}**")
        if df.empty:
            st.info("Результаты поиска отсутствуют. Измените параметры фильтрации.")
        else:
            display = df.drop(columns=["id"], errors="ignore")
            display = display.rename(columns={
                "student_name": "Студент", "student_card_num": "Номер зачётки",
                "group_name": "Группа", "subject_name": "Дисциплина",
                "lesson_date": "Дата занятия", "topic": "Тема",
                "work_type_name": "Тип работы", "weight": "Вес",
                "grade": "Оценка", "attendance": "Посещаемость",
            })
            st.dataframe(display, use_container_width=True, hide_index=True)
            col1, col2 = st.columns(2)
            try:
                col1.download_button(
                    "Экспорт CSV",
                    data=reporting.export_records(df, "csv"),
                    file_name="records.csv",
                    mime="text/csv; charset=utf-8",
                )
                col2.download_button(
                    "Экспорт XLSX",
                    data=reporting.export_records(df, "xlsx"),
                    file_name="records.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except ValidationError as error:
                st.error(str(error))


def render_statistics():
    st.title("Статистика и аналитика")
    col1, col2 = st.columns(2)
    date_from = col1.date_input("Период с", value=date(2026, 1, 1), key="st_from")
    date_to = col2.date_input("Период по", value=date(2026, 12, 31), key="st_to")

    groups = catalog_manager.list_groups()
    group_options = {"Все группы": None}
    for g in groups:
        group_options[f"{g['name']} ({g['course']} курс)"] = g["id"]
    group_label = st.selectbox("Группа", list(group_options.keys()), key="st_group")
    group_id = group_options[group_label]

    records_df = reporting.load_group_records(group_id=group_id)
    filtered = analytics.filter_by_period(records_df, date_from, date_to)

    if filtered.empty:
        st.warning("Нет данных за выбранный период.")
        return

    kpi = analytics.compute_kpi(filtered)
    st.subheader("Показатели за период")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Студентов", kpi["students_count"])
    c2.metric("Дисциплин", kpi["subjects_count"])
    c3.metric("Занятий", kpi["lessons_count"])
    c4.metric("Оценок", kpi["grades_count"])
    c5.metric("Посещаемость", f"{kpi['attendance_pct']:.1f}%" if kpi["attendance_pct"] is not None else "—")
    c1, c2, c3 = st.columns(3)
    c1.metric("Средний балл", f"{kpi['avg_grade']:.2f}" if kpi["avg_grade"] is not None else "—")
    c2.metric("Взвешенный балл", f"{kpi['weighted_avg']:.2f}" if kpi["weighted_avg"] is not None else "—")
    c3.metric("Отличников / В зоне риска", f"{kpi['excellent_count']} / {kpi['at_risk_count']}")

    st.subheader("Графики")
    fig1 = reporting.build_distribution_chart(filtered)
    fig2 = reporting.build_trend_chart(filtered)
    fig3 = reporting.build_attendance_chart(filtered)
    fig4 = reporting.build_subject_chart(group_id)
    col_a, col_b = st.columns(2)
    col_a.pyplot(fig1)
    col_b.pyplot(fig2)
    col_a.pyplot(fig3)
    col_b.pyplot(fig4)

    st.subheader("Группировка данных")
    group_by_label = st.selectbox(
        "Группировать по",
        ["Группа", "Дисциплина", "Тип работы"],
        key="st_group_by",
    )
    mapping = {"Группа": "group_name", "Дисциплина": "subject_name", "Тип работы": "work_type_name"}
    grouped = analytics.group_summary(filtered, mapping[group_by_label])
    if grouped.empty:
        st.info("Нет данных для группировки.")
    else:
        st.dataframe(grouped, use_container_width=True, hide_index=True)
        col1, col2 = st.columns(2)
        try:
            col1.download_button(
                "Экспорт аналитического отчёта CSV",
                data=reporting.export_analytics_report(filtered, date_from, date_to, mapping[group_by_label], "csv"),
                file_name="analytics.csv",
                mime="text/csv; charset=utf-8",
            )
            col2.download_button(
                "Экспорт аналитического отчёта XLSX",
                data=reporting.export_analytics_report(filtered, date_from, date_to, mapping[group_by_label], "xlsx"),
                file_name="analytics.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        except ValidationError as error:
            st.error(str(error))


def render_statements():
    st.title("Итоговые ведомости и экспорт")
    group_id = select_group("Группа", key="v_group")
    if group_id is None:
        return
    students = catalog_manager.list_students(group_id)
    if not students:
        st.warning("В группе нет студентов. Экспорт недоступен.")
        return

    semester_filter = st.selectbox(
        "Семестр", ["Все семестры"] + [str(i) for i in range(1, 13)], key="v_sem"
    )
    semester = None if semester_filter == "Все семестры" else int(semester_filter)
    summary = reporting.build_summary(group_id, semester=semester)
    if summary.empty:
        st.warning("Нет данных для формирования ведомости.")
        return
    display = summary.rename(columns={
        "full_name": "ФИО Студента", "avg_grade": "Ср.балл",
        "weighted_avg": "Взвеш.балл", "attendance_pct": "Посещ-ть, %", "final_grade": "Итог",
    })
    st.dataframe(display.drop(columns=["student_id"]), use_container_width=True, hide_index=True)
    try:
        csv_bytes = reporting.export_summary_csv(group_id, semester=semester)
        st.download_button(
            "Скачать ведомость в CSV",
            data=csv_bytes,
            file_name="vedomost.csv",
            mime="text/csv; charset=utf-8",
        )
    except ValidationError as error:
        st.warning(str(error))


def render_action_log():
    st.title("Журнал действий")
    try:
        action_types = ["Все"] + action_log.distinct_values("action_type")
        object_types = ["Все"] + action_log.distinct_values("object_type")
        results = ["Все"] + action_log.distinct_values("result")
        usernames = ["Все"] + action_log.distinct_values("username")
    except StorageError as error:
        st.error(str(error))
        return

    col1, col2, col3, col4 = st.columns(4)
    action_type = col1.selectbox("Действие", action_types, key="al_action")
    object_type = col2.selectbox("Объект", object_types, key="al_object")
    result = col3.selectbox("Результат", results, key="al_result")
    username = col4.selectbox("Пользователь", usernames, key="al_user")
    col5, col6 = st.columns(2)
    date_from = col5.date_input("Дата от", value=date(2026, 1, 1), key="al_from")
    date_to = col6.date_input("Дата до", value=date(2026, 12, 31), key="al_to")
    search_text = st.text_input("Поиск по описанию", key="al_search")

    df = action_log.list_actions(
        action_type=None if action_type == "Все" else action_type,
        object_type=None if object_type == "Все" else object_type,
        result=None if result == "Все" else result,
        username=None if username == "Все" else username,
        date_from=date_from,
        date_to=date_to,
        search=search_text or None,
    )

    st.write(f"Найдено записей: **{len(df)}**")
    if df.empty:
        st.info("Журнал действий пуст или записи не соответствуют фильтрам.")
    else:
        display = df.copy()
        display = display.rename(columns={
            "created_at": "Дата и время", "action_type": "Действие",
            "object_type": "Объект", "object_id": "ID объекта",
            "result": "Результат", "username": "Пользователь",
            "old_values": "Было", "new_values": "Стало",
        })
        display = display.drop(columns=["id"], errors="ignore")
        st.dataframe(display, use_container_width=True, hide_index=True)
        try:
            st.download_button(
                "Экспорт журнала CSV",
                data=reporting.export_action_log(df, "csv"),
                file_name="action_log.csv",
                mime="text/csv; charset=utf-8",
            )
        except ValidationError as error:
            st.error(str(error))


def main():
    init_state()
    show_message()
    st.sidebar.title("МЕНЮ")
    page = st.sidebar.radio(
        "Раздел",
        ["Журнал", "Поиск", "Статистика", "Ведомости", "Журнал действий"],
    )
    st.sidebar.divider()
    render_catalog_management()
    st.sidebar.divider()
    if st.sidebar.button("Заполнить демо-данными (30+ записей)"):
        try:
            result = catalog_manager.seed_demo_data()
            set_message(
                "success",
                f"Создано: групп={result['groups']}, студентов={result['students']}, "
                f"занятий={result['lessons']}, записей={result['records']}",
            )
            st.rerun()
        except AppError as error:
            st.sidebar.error(str(error))

    try:
        catalog_manager.list_groups()
    except StorageError as error:
        st.error(str(error))
        st.stop()

    if page == "Журнал":
        render_journal()
    elif page == "Поиск":
        render_search()
    elif page == "Статистика":
        render_statistics()
    elif page == "Ведомости":
        render_statements()
    else:
        render_action_log()


if __name__ == "__main__":
    main()