from __future__ import annotations

import os
import sys
from datetime import date

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import pandas as pd
import streamlit as st

from modules import (
    action_log,
    analytics,
    auth,
    backup,
    bulk_ops,
    catalog_manager,
    importer,
    notifications,
    reporting,
    search,
)
from storage import database as db
from storage import init_fix
from storage.database import (
    AppError,
    ConflictError,
    StorageError,
    ValidationError,
    ensure_database,
)

st.set_page_config(page_title="Электронный журнал успеваемости", layout="wide")


def init_state():
    if "message" not in st.session_state:
        st.session_state["message"] = None
    if "user" not in st.session_state:
        st.session_state["user"] = None


def set_message(kind: str, text: str):
    st.session_state["message"] = (kind, text)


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


def current_user() -> dict:
    return st.session_state["user"]


def select_group(label="Группа", key=None) -> int | None:
    groups = catalog_manager.list_groups(actor=current_user())
    if not groups:
        st.info("Группы не найдены.")
        return None
    options = {f"{g['name']} ({g['course']} курс)": g["id"] for g in groups}
    selected = st.selectbox(label, list(options.keys()), key=key)
    return options[selected]


def select_subject(label="Дисциплина", key=None) -> int | None:
    subjects = catalog_manager.list_subjects(actor=current_user())
    if not subjects:
        st.info("Дисциплины не найдены.")
        return None
    options = {f"{s['name']} ({s['semester']} сем.)": s["id"] for s in subjects}
    selected = st.selectbox(label, list(options.keys()), key=key)
    return options[selected]


def render_login():
    st.title("Вход в электронный журнал")
    st.caption("Демо-учётные записи: admin / admin123, teacher / teacher123, student / student123")
    if st.button("Создать пользователей по умолчанию"):
        try:
            auth.ensure_default_users()
            set_message("success", "Созданы admin/admin123, teacher/teacher123, student/student123")
            st.rerun()
        except AppError as error:
            st.error(str(error))
    with st.form("login_form"):
        username = st.text_input("Логин")
        password = st.text_input("Пароль", type="password")
        submitted = st.form_submit_button("Войти")
    if submitted:
        try:
            user = auth.authenticate(username, password)
            st.session_state["user"] = user
            set_message("success", f"Добро пожаловать, {user['full_name']}!")
            st.rerun()
        except AppError as error:
            st.error(str(error))


def render_profile():
    user = current_user()
    st.title("Личный профиль")
    st.write(f"Логин: **{user['username']}**")
    st.write(f"Роль: **{auth.ROLE_LABELS.get(user['role'], user['role'])}**")
    with st.form("profile_form"):
        full_name = st.text_input("ФИО", value=user.get("full_name", ""))
        email = st.text_input("Email", value=user.get("email") or "")
        if st.form_submit_button("Сохранить профиль"):
            try:
                auth.update_profile(user, full_name, email)
                set_message("success", "Профиль обновлён")
                st.rerun()
            except AppError as error:
                st.error(str(error))

    st.subheader("Смена пароля")
    with st.form("password_form"):
        old_password = st.text_input("Текущий пароль", type="password")
        new_password = st.text_input("Новый пароль", type="password")
        confirm_password = st.text_input("Подтверждение пароля", type="password")
        if st.form_submit_button("Изменить пароль"):
            try:
                if new_password != confirm_password:
                    raise ValidationError("Пароли не совпадают")
                auth.change_password(user, old_password, new_password)
                set_message("success", "Пароль изменён")
                st.rerun()
            except AppError as error:
                st.error(str(error))


def render_notifications():
    user = current_user()
    st.title("Уведомления")
    df = notifications.list_notifications(user["id"])
    unread = notifications.count_unread(user["id"])
    col1, col2 = st.columns([1, 1])
    col1.write(f"Непрочитанных: **{unread}**")
    if col2.button("Отметить все как прочитанные") and unread > 0:
        try:
            notifications.mark_all_read(user["id"])
            set_message("success", "Все уведомления отмечены как прочитанные")
            st.rerun()
        except AppError as error:
            st.error(str(error))
    if df.empty:
        st.info("Уведомлений пока нет.")
        return
    display = df.rename(columns={
        "created_at": "Дата и время",
        "title": "Заголовок",
        "message": "Сообщение",
        "event_type": "Тип события",
        "is_read": "Прочитано",
    })
    display = display[["Дата и время", "Заголовок", "Сообщение", "Тип события", "Прочитано"]]
    st.dataframe(display, use_container_width=True, hide_index=True)
    unread_df = df[~df["is_read"].astype(bool)]
    if not unread_df.empty:
        opts = {f"#{r['id']} — {r['title']}": int(r["id"]) for _, r in unread_df.iterrows()}
        selected_label = st.selectbox("Отметить уведомление прочитанным", list(opts.keys()))
        if st.button("Отметить прочитанным"):
            try:
                notifications.mark_read(opts[selected_label], user["id"])
                set_message("success", "Уведомление отмечено прочитанным")
                st.rerun()
            except AppError as error:
                st.error(str(error))


def render_admin_panel():
    user = current_user()
    auth.require_permission(user, "view_admin_panel")
    st.title("Административная панель")
    stats = auth.user_stats(user)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Всего пользователей", stats["total"])
    c2.metric("Активных", stats["active"])
    c3.metric("Заблокировано", stats["blocked"])
    c4.metric("Преподавателей", stats["teachers"])
    c5.metric("Студентов", stats["students"])

    with st.expander("Создать пользователя"):
        with st.form("create_user_form"):
            col1, col2 = st.columns(2)
            username = col1.text_input("Логин")
            password = col1.text_input("Пароль", type="password")
            full_name = col2.text_input("ФИО")
            email = col2.text_input("Email")
            role = col1.selectbox("Роль", list(auth.ROLES))
            students = catalog_manager.list_students(actor=user)
            student_opts = {"Не привязывать": None}
            for s in students:
                student_opts[f"{s['full_name']} ({s['student_card_num']})"] = s["id"]
            student_label = col2.selectbox("Привязать студента (для роли student)", list(student_opts.keys()))
            if st.form_submit_button("Создать"):
                try:
                    auth.create_user(
                        user,
                        username,
                        password,
                        full_name,
                        role=role,
                        email=email,
                        student_id=student_opts[student_label] if role == "student" else None,
                    )
                    set_message("success", "Пользователь создан")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

    st.subheader("Список пользователей")
    col1, col2, col3 = st.columns(3)
    q = col1.text_input("Поиск по логину/ФИО/email")
    role_filter = col2.selectbox("Роль", ["Все"] + list(auth.ROLES))
    active_filter = col3.selectbox("Статус", ["Все", "Активные", "Заблокированные"])
    active_val = None
    if active_filter == "Активные":
        active_val = True
    elif active_filter == "Заблокированные":
        active_val = False
    users_df = auth.list_users(
        user,
        search=q or None,
        role=None if role_filter == "Все" else role_filter,
        active=active_val,
    )
    st.write(f"Найдено пользователей: **{len(users_df)}**")
    if users_df.empty:
        st.info("Пользователи не найдены.")
        return
    display = users_df.rename(columns={
        "id": "ID",
        "username": "Логин",
        "full_name": "ФИО",
        "email": "Email",
        "role": "Роль",
        "is_active": "Активен",
        "created_at": "Создан",
        "last_login": "Последний вход",
        "student_id": "ID студента",
    })
    st.dataframe(display, use_container_width=True, hide_index=True)

    st.subheader("Управление выбранным пользователем")
    user_opts = {f"#{r['id']} {r['username']} ({r['role']})": int(r["id"]) for _, r in users_df.iterrows()}
    selected_label = st.selectbox("Пользователь", list(user_opts.keys()))
    target_id = user_opts[selected_label]
    target = users_df[users_df["id"] == target_id].iloc[0].to_dict()

    col1, col2, col3 = st.columns(3)
    with col1:
        new_role = st.selectbox(
            "Новая роль", list(auth.ROLES), index=list(auth.ROLES).index(target["role"]), key="admin_new_role"
        )
        if st.button("Изменить роль", key="admin_change_role_btn"):
            try:
                auth.change_user_role(user, target_id, new_role)
                set_message("success", "Роль изменена")
                st.rerun()
            except AppError as error:
                st.error(str(error))
    with col2:
        if target["is_active"]:
            if st.checkbox("Подтверждаю блокировку", key="admin_confirm_block"):
                if st.button("Заблокировать", key="admin_block_btn"):
                    try:
                        auth.set_user_active(user, target_id, False)
                        set_message("success", "Пользователь заблокирован")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
        else:
            if st.button("Разблокировать", key="admin_unblock_btn"):
                try:
                    auth.set_user_active(user, target_id, True)
                    set_message("success", "Пользователь разблокирован")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))
    with col3:
        if st.checkbox("Подтверждаю удаление", key="admin_confirm_delete"):
            if st.button("Удалить пользователя", key="admin_delete_btn"):
                try:
                    auth.delete_user(user, target_id)
                    set_message("success", "Пользователь удалён")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

    st.subheader("Журнал действий пользователя")
    logs = action_log.list_actions(username=target["username"], limit=200)
    st.write(f"Записей активности: **{len(logs)}**")
    if logs.empty:
        st.info("Активность пользователя отсутствует.")
    else:
        log_display = logs.drop(columns=["id"], errors="ignore").rename(columns={
            "created_at": "Дата и время",
            "action_type": "Действие",
            "object_type": "Объект",
            "object_id": "ID объекта",
            "result": "Результат",
            "username": "Пользователь",
            "user_id": "ID пользователя",
            "old_values": "Было",
            "new_values": "Стало",
        })
        st.dataframe(log_display, use_container_width=True, hide_index=True)


def render_catalog_management():
    user = current_user()
    if user["role"] != "admin":
        return
    with st.sidebar.expander("Управление справочниками"):
        st.subheader("Группа")
        with st.form("create_group_form"):
            name = st.text_input("Название группы", key="cg_name")
            course = st.number_input("Курс", min_value=1, max_value=6, value=1, key="cg_course")
            year = st.number_input("Год поступления", min_value=2000, max_value=2100, value=2024, key="cg_year")
            if st.form_submit_button("Создать группу"):
                try:
                    catalog_manager.create_group(name, course, year, actor=user)
                    set_message("success", "Группа создана")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

        groups = catalog_manager.list_groups(actor=user)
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
                        catalog_manager.update_group(selected_group["id"], new_name, new_course, new_year, actor=user)
                        set_message("success", "Группа обновлена")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
            if st.checkbox("Подтверждаю удаление группы", key="confirm_del_group"):
                if st.button("Удалить группу", key="delete_group_btn"):
                    try:
                        catalog_manager.delete_group(selected_group["id"], actor=user)
                        set_message("success", "Группа удалена")
                        st.rerun()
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
                        catalog_manager.create_student(group_id, full_name, card, actor=user)
                        set_message("success", "Студент добавлен")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
            

        st.subheader("Дисциплина")
        teachers = [u for u in auth.list_users(user).to_dict("records") if u["role"] == "teacher"]
        teacher_opts = {"Не назначен": None}
        for t in teachers:
            teacher_opts[f"{t['full_name']} ({t['username']})"] = int(t["id"])
        with st.form("create_subject_form"):
            sub_name = st.text_input("Название дисциплины", key="csub_name")
            sub_semester = st.number_input("Семестр", min_value=1, max_value=12, value=1, key="csub_sem")
            sub_teacher = st.text_input("ФИО преподавателя", key="csub_teacher")
            t_label = st.selectbox("Пользователь-преподаватель", list(teacher_opts.keys()), key="csub_tuser")
            if st.form_submit_button("Создать дисциплину"):
                try:
                    catalog_manager.create_subject(
                        sub_name, sub_semester, sub_teacher,
                        teacher_user_id=teacher_opts[t_label],
                        actor=user,
                    )
                    set_message("success", "Дисциплина создана")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))

        subjects = catalog_manager.list_subjects(actor=user)
        if subjects:
            subject_options = {f"{s['name']} (id={s['id']})": s for s in subjects}
            selected_subject_label = st.selectbox("Редактировать/удалить дисциплину", list(subject_options.keys()), key="msub_select")
            selected_subject = subject_options[selected_subject_label]
            with st.form("edit_subject_form"):
                new_sub_name = st.text_input("Новое название", value=selected_subject["name"], key="msub_name")
                new_sub_semester = st.number_input("Новый семестр", min_value=1, max_value=12, value=int(selected_subject["semester"]), key="msub_sem")
                new_teacher = st.text_input("Новый преподаватель", value=selected_subject["teacher_name"], key="msub_teacher")
                cur_t = None
                for k, v in teacher_opts.items():
                    if v == selected_subject.get("teacher_user_id"):
                        cur_t = k
                        break
                t_label2 = st.selectbox(
                    "Пользователь-преподаватель",
                    list(teacher_opts.keys()),
                    index=list(teacher_opts.keys()).index(cur_t) if cur_t else 0,
                    key="msub_tuser",
                )
                if st.form_submit_button("Сохранить дисциплину"):
                    try:
                        catalog_manager.update_subject(
                            selected_subject["id"], new_sub_name, new_sub_semester,
                            new_teacher, teacher_user_id=teacher_opts[t_label2],
                            actor=user,
                        )
                        set_message("success", "Дисциплина обновлена")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))
            if st.checkbox("Подтверждаю удаление дисциплины", key="confirm_del_subject"):
                if st.button("Удалить дисциплину", key="delete_subject_btn"):
                    try:
                        catalog_manager.delete_subject(selected_subject["id"], actor=user)
                        set_message("success", "Дисциплина удалена")
                        st.rerun()
                    except AppError as error:
                        st.error(str(error))

        st.subheader("Тип работы")
        with st.form("create_work_type_form"):
            wt_name = st.text_input("Название типа работы", key="cwt_name")
            wt_weight = st.number_input("Вес", min_value=0.1, max_value=10.0, value=1.0, step=0.1, key="cwt_weight")
            if st.form_submit_button("Создать тип работы"):
                try:
                    catalog_manager.create_work_type(wt_name, wt_weight, actor=user)
                    set_message("success", "Тип работы создан")
                    st.rerun()
                except AppError as error:
                    st.error(str(error))


def render_journal():
    user = current_user()
    st.title("Электронный журнал успеваемости")
    group_id = select_group("Группа", key="j_group")
    if group_id is None:
        return
    subject_id = select_subject("Дисциплина", key="j_subject")
    if subject_id is None:
        return

    lessons = catalog_manager.list_lessons(group_id, subject_id, actor=user)
    if user["role"] in ("admin", "teacher"):
        with st.expander("Создать занятие"):
            work_types = catalog_manager.list_work_types()
            if not work_types:
                st.info("Сначала создайте тип работы.")
            else:
                wt_options = {f"{wt['name']} (вес {wt['weight']})": wt["id"] for wt in work_types}
                with st.form("create_lesson_form"):
                    lesson_date = st.date_input("Дата занятия", value=date.today())
                    topic = st.text_input("Тема занятия")
                    wt_label = st.selectbox("Тип работы", list(wt_options.keys()))
                    if st.form_submit_button("Добавить занятие"):
                        try:
                            catalog_manager.create_lesson(
                                group_id, subject_id, wt_options[wt_label],
                                lesson_date, topic, actor=user,
                            )
                            set_message("success", "Занятие создано")
                            st.rerun()
                        except AppError as error:
                            st.error(str(error))

    if not lessons:
        st.warning("Занятий не найдено.")
        return

    lesson_options = {
        f"{l['lesson_date']} — {l['topic']} [{l['work_type_name']}, вес {l['weight']}]": l["id"]
        for l in lessons
    }
    selected_lesson_label = st.selectbox("Занятие", list(lesson_options.keys()), key="j_lesson")
    lesson_id = lesson_options[selected_lesson_label]
    rows = catalog_manager.get_journal_rows(lesson_id, actor=user)
    if not rows:
        st.warning("В группе нет студентов.")
        return
    df = pd.DataFrame(rows)
    df = df.rename(columns={
        "full_name": "ФИО Студента",
        "attendance": "Статус",
        "grade": "Оценка",
        "weight": "Вес",
    })
    df["Статус"] = df["Статус"].fillna("")
    df["Оценка"] = df["Оценка"].astype("Int64")
    if user["role"] == "student":
        st.dataframe(df.drop(columns=["student_id"]), use_container_width=True, hide_index=True)
        return
    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        disabled=["ФИО Студента", "Вес"],
        column_config={
            "Статус": st.column_config.SelectboxColumn(
                options=["", "П", "Н", "У", "Б"], required=False
            ),
            "Оценка": st.column_config.NumberColumn(min_value=2, max_value=5, step=1),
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
            attendance = str(row["Статус"]).strip()
            if grade_value is None and attendance == "":
                continue
            if attendance == "":
                errors.append(f"{row['ФИО Студента']}: не выбран статус посещаемости")
                continue
            try:
                catalog_manager.save_record(lesson_id, student_id, grade_value, attendance, actor=user)
                saved += 1
            except AppError as error:
                errors.append(f"{row['ФИО Студента']}: {error}")
        if errors:
            st.error("Ошибки сохранения:\n" + "\n".join(errors))
        else:
            set_message("success", f"Сохранено записей: {saved}")
            st.rerun()


def render_search():
    user = current_user()
    st.title("Поиск, фильтрация и сортировка")
    tabs = ["Студенты", "Записи (оценки)"] if user["role"] != "student" else ["Записи (оценки)"]
    tab_objs = st.tabs(tabs)
    if user["role"] != "student":
        with tab_objs[0]:
            st.subheader("Поиск студентов")
            with st.form("student_search_form"):
                col1, col2, col3 = st.columns(3)
                search_text = col1.text_input("Поиск (ФИО, зачётка, группа)", key="ss_search")
                groups = catalog_manager.list_groups(actor=user) if user["role"] == "admin" else []
                group_options = {g["name"]: g["id"] for g in groups}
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
            group_id = group_options.get(group_label) if group_label != "Все" else None
            df = search.search_students(
                search=st.session_state.get("ss_search") or None,
                group_id=group_id,
                course=st.session_state.get("ss_course") or None,
                admission_year=st.session_state.get("ss_year") or None,
                sort_by=search.STUDENT_SORT_FIELDS.get(st.session_state.get("ss_sort", "ФИО"), "full_name"),
                descending=st.session_state.get("ss_dir") == "По убыванию",
                actor=user,
            )
            st.write(f"Найдено записей: **{len(df)}**")
            if df.empty:
                st.info("Результаты поиска отсутствуют.")
            else:
                display = df.drop(columns=["id", "group_id"], errors="ignore").rename(columns={
                    "full_name": "ФИО", "student_card_num": "Номер зачётки",
                    "group_name": "Группа", "course": "Курс", "admission_year": "Год поступления",
                })
                st.dataframe(display, use_container_width=True, hide_index=True)
                if user["role"] == "admin":
                    try:
                        st.download_button(
                            "Экспорт CSV",
                            data=reporting.export_students(df, "csv", actor=user),
                            file_name="students.csv",
                            mime="text/csv; charset=utf-8",
                        )
                    except ValidationError as error:
                        st.error(str(error))

    with tab_objs[-1]:
        st.subheader("Поиск записей (оценок)")
        with st.form("record_search_form"):
            col1, col2, col3, col4 = st.columns(4)
            search_text = col1.text_input("Поиск (студент, дисциплина, тема)", key="rs_search")
            groups = catalog_manager.list_groups(actor=user) if user["role"] == "admin" else []
            group_options = {g["name"]: g["id"] for g in groups}
            group_label = col2.selectbox("Группа", ["Все"] + list(group_options.keys()), key="rs_group")
            subjects = catalog_manager.list_subjects(actor=user)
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
            st.form_submit_button("Применить")
            if st.form_submit_button("Сбросить фильтры"):
                for k in [
                    "rs_search", "rs_group", "rs_subject", "rs_attendance",
                    "rs_date_from", "rs_date_to", "rs_grade_min", "rs_grade_max",
                    "rs_sort", "rs_dir",
                ]:
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()

        group_id = group_options.get(group_label) if group_label != "Все" else None
        subject_id = subject_options.get(subject_label) if subject_label != "Все" else None
        attendance = None if attendance_label == "Все" else attendance_label
        try:
            df = search.search_records(
                search=st.session_state.get("rs_search") or None,
                group_id=group_id,
                subject_id=subject_id,
                date_from=st.session_state.get("rs_date_from"),
                date_to=st.session_state.get("rs_date_to"),
                grade_min=st.session_state.get("rs_grade_min") or None,
                grade_max=st.session_state.get("rs_grade_max") if st.session_state.get("rs_grade_max", 5) < 5 else None,
                attendance=attendance,
                sort_by=search.RECORD_SORT_FIELDS.get(st.session_state.get("rs_sort", "Дата занятия"), "lesson_date"),
                descending=st.session_state.get("rs_dir") == "По убыванию",
                actor=user,
            )
        except AppError as error:
            st.error(str(error))
            return
        st.write(f"Найдено записей: **{len(df)}**")
        if df.empty:
            st.info("Результаты поиска отсутствуют.")
        else:
            display = df.drop(columns=["id", "student_id", "subject_id"], errors="ignore").rename(columns={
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
                    data=reporting.export_records(df, "csv", actor=user),
                    file_name="records.csv",
                    mime="text/csv; charset=utf-8",
                )
                col2.download_button(
                    "Экспорт XLSX",
                    data=reporting.export_records(df, "xlsx", actor=user),
                    file_name="records.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except ValidationError as error:
                st.error(str(error))


def render_statistics():
    user = current_user()
    st.title("Статистика и аналитика")
    col1, col2 = st.columns(2)
    date_from = col1.date_input("Период с", value=date(2026, 1, 1), key="st_from")
    date_to = col2.date_input("Период по", value=date(2026, 12, 31), key="st_to")

    group_id = None
    if user["role"] == "admin":
        groups = catalog_manager.list_groups(actor=user)
        group_options = {"Все группы": None}
        for g in groups:
            group_options[f"{g['name']} ({g['course']} курс)"] = g["id"]
        group_label = st.selectbox("Группа", list(group_options.keys()), key="st_group")
        group_id = group_options[group_label]

    try:
        records_df = reporting.load_group_records(group_id=group_id, actor=user)
    except AppError as error:
        st.error(str(error))
        return
    filtered = analytics.filter_by_period(records_df, date_from, date_to)
    if filtered.empty:
        st.warning("Нет данных за выбранный период.")
        return

    kpi = analytics.compute_kpi(filtered)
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
    fig4 = reporting.build_subject_chart(filtered)
    col_a, col_b = st.columns(2)
    col_a.pyplot(fig1)
    col_b.pyplot(fig2)
    col_a.pyplot(fig3)
    col_b.pyplot(fig4)

    st.subheader("Группировка данных")
    group_by_label = st.selectbox("Группировать по", ["Группа", "Дисциплина", "Тип работы"], key="st_group_by")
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
                data=reporting.export_analytics_report(filtered, date_from, date_to, mapping[group_by_label], "csv", actor=user),
                file_name="analytics.csv",
                mime="text/csv; charset=utf-8",
            )
            col2.download_button(
                "Экспорт аналитического отчёта XLSX",
                data=reporting.export_analytics_report(filtered, date_from, date_to, mapping[group_by_label], "xlsx", actor=user),
                file_name="analytics.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        except ValidationError as error:
            st.error(str(error))


def render_statements():
    user = current_user()
    st.title("Итоговые ведомости и экспорт")
    group_id = None
    if user["role"] in ("admin", "teacher"):
        group_id = select_group("Группа", key="v_group")
        if group_id is None:
            return
    semester_filter = st.selectbox("Семестр", ["Все семестры"] + [str(i) for i in range(1, 13)], key="v_sem")
    semester = None if semester_filter == "Все семестры" else int(semester_filter)
    try:
        summary = reporting.build_summary(group_id, semester=semester, actor=user)
    except AppError as error:
        st.error(str(error))
        return
    if summary.empty:
        st.warning("Нет данных для формирования ведомости.")
        return
    display = summary.rename(columns={
        "full_name": "ФИО Студента", "avg_grade": "Ср.балл",
        "weighted_avg": "Взвеш.балл", "attendance_pct": "Посещ-ть, %", "final_grade": "Итог",
    })
    st.dataframe(display.drop(columns=["student_id"]), use_container_width=True, hide_index=True)
    try:
        csv_bytes = reporting.export_summary_csv(group_id, semester=semester, actor=user)
        st.download_button(
            "Скачать ведомость в CSV",
            data=csv_bytes,
            file_name="vedomost.csv",
            mime="text/csv; charset=utf-8",
        )
    except ValidationError as error:
        st.warning(str(error))


def render_action_log():
    user = current_user()
    auth.require_permission(user, "view_action_log")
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
        display = df.drop(columns=["id"], errors="ignore").rename(columns={
            "created_at": "Дата и время", "action_type": "Действие",
            "object_type": "Объект", "object_id": "ID объекта",
            "result": "Результат", "username": "Пользователь",
            "user_id": "ID пользователя", "old_values": "Было", "new_values": "Стало",
        })
        st.dataframe(display, use_container_width=True, hide_index=True)
        try:
            st.download_button(
                "Экспорт журнала CSV",
                data=reporting.export_action_log(df, "csv", actor=user),
                file_name="action_log.csv",
                mime="text/csv; charset=utf-8",
            )
        except ValidationError as error:
            st.error(str(error))

def render_import():
    user = current_user()
    auth.require_permission(user, "manage_catalogs")
    st.title("Импорт данных из файла (CSV / XLSX / JSON)")
    st.caption(
        "Обязательные поля: full_name, student_card_num, group_name (или group_id). "
        "Дубликаты по номеру зачётки отклоняются."
    )
    uploaded = st.file_uploader(
        "Выберите файл",
        type=["csv", "xlsx", "json"],
        key="import_uploader",
    )
    if uploaded is not None:
        raw = uploaded.getvalue()
        if st.button("Проверить и показать предпросмотр"):
            try:
                analysis = importer.analyze_import(raw, uploaded.name, actor=user)
                st.session_state["import_analysis"] = analysis
            except AppError as error:
                st.session_state["import_analysis"] = None
                st.error(str(error))

    analysis = st.session_state.get("import_analysis")
    if analysis:
        st.write(
            f"Файл: **{analysis['filename']}** | Всего строк: **{analysis['total_rows']}** | "
            f"Валидных: **{analysis['valid_count']}** | Отклонённых: **{analysis['invalid_count']}**"
        )
        if analysis["invalid_rows"]:
            st.subheader("Ошибки")
            err_df = pd.DataFrame(
                [
                    {
                        "Строка": e["row_number"],
                        "Причина": e["errors"],
                        "Данные": str(e["data"]),
                    }
                    for e in analysis["invalid_rows"]
                ]
            )
            st.dataframe(err_df, use_container_width=True, hide_index=True)
        st.subheader("Предпросмотр валидных записей")
        if analysis["preview"].empty:
            st.warning("Нет валидных записей для импорта.")
        else:
            st.dataframe(analysis["preview"], use_container_width=True, hide_index=True)
            st.checkbox("Подтверждаю импорт валидных записей в БД", key="import_confirm")
            if st.session_state.get("import_confirm") and st.button("Выполнить импорт"):
                try:
                    result = importer.execute_import(analysis["valid_rows"], actor=user)
                    st.session_state["import_analysis"] = None
                    set_message(
                        "success",
                        f"Импорт завершён: добавлено {result['inserted']}, пропущено дубликатов {result['skipped']}",
                    )
                    st.rerun()
                except AppError as error:
                    st.error(str(error))


def render_bulk_operations():
    user = current_user()
    st.title("Массовые операции")
    tab1, tab2 = st.tabs(["Массовые оценки и посещаемость", "Массовый перевод студентов"])

    with tab1:
        st.subheader("Массовое выставление оценок и посещаемости")
        group_id = select_group("Группа", key="b_group")
        if group_id is None:
            return
        subject_id = select_subject("Дисциплина", key="b_subject")
        if subject_id is None:
            return
        lessons = catalog_manager.list_lessons(group_id, subject_id, actor=user)
        if not lessons:
            st.warning("Занятий не найдено.")
        else:
            lesson_options = {
                f"{l['lesson_date']} — {l['topic']} [{l['work_type_name']}]": l["id"]
                for l in lessons
            }
            selected_lesson_label = st.selectbox("Занятие", list(lesson_options.keys()), key="b_lesson")
            lesson_id = lesson_options[selected_lesson_label]
            rows = catalog_manager.get_journal_rows(lesson_id, actor=user)
            if not rows:
                st.warning("В группе нет студентов.")
            else:
                df = pd.DataFrame(rows).rename(columns={
                    "full_name": "ФИО Студента",
                    "attendance": "Статус",
                    "grade": "Оценка",
                    "weight": "Вес",
                })
                df.insert(0, "Выбрать", False)
                df["Статус"] = df["Статус"].fillna("")
                df["Оценка"] = df["Оценка"].astype("Int64")
                edited = st.data_editor(
                    df,
                    hide_index=True,
                    use_container_width=True,
                    disabled=["ФИО Студента", "Вес", "student_id"],
                    column_config={
                        "Выбрать": st.column_config.CheckboxColumn("Выбрать", default=False),
                        "Статус": st.column_config.SelectboxColumn(
                            options=["", "П", "Н", "У", "Б"], required=False
                        ),
                        "Оценка": st.column_config.NumberColumn(min_value=2, max_value=5, step=1),
                    },
                    key=f"bulk_editor_{lesson_id}",
                )
                selected = edited[edited["Выбрать"] == True]
                st.write(f"Выбрано записей: **{len(selected)}**")
                st.checkbox("Подтверждаю массовое сохранение выбранных записей", key="bulk_confirm_records")
                if st.session_state.get("bulk_confirm_records") and st.button("Применить массово"):
                    items = []
                    for _, row in selected.iterrows():
                        grade = row["Оценка"]
                        items.append({
                            "student_id": int(row["student_id"]),
                            "grade": None if pd.isna(grade) else int(grade),
                            "attendance": str(row["Статус"]).strip(),
                        })
                    try:
                        result = bulk_ops.bulk_save_records(lesson_id, items, actor=user)
                        st.success(
                            f"Обработано: {result['processed']}, успешно: {result['success']}, ошибок: {result['failed']}"
                        )
                        if result["errors"]:
                            st.error("Ошибки по записям:")
                            st.dataframe(pd.DataFrame(result["errors"]), use_container_width=True)
                    except AppError as error:
                        st.error(str(error))

    with tab2:
        st.subheader("Массовый перевод студентов в другую группу")
        groups = catalog_manager.list_groups(actor=user)
        if len(groups) < 2:
            st.info("Для перевода нужно минимум две группы.")
            return
        group_opts = {g["name"]: g["id"] for g in groups}
        src_label = st.selectbox("Исходная группа", list(group_opts.keys()), key="bt_src")
        src_id = group_opts[src_label]
        students = catalog_manager.list_students(src_id, actor=user)
        if not students:
            st.warning("В исходной группе нет студентов.")
            return
        df_st = pd.DataFrame(students)
        df_st.insert(0, "Выбрать", False)
        edited_st = st.data_editor(
            df_st,
            hide_index=True,
            use_container_width=True,
            disabled=["id", "group_id", "user_id"],
            column_config={"Выбрать": st.column_config.CheckboxColumn("Выбрать", default=False)},
            key="bulk_transfer_editor",
        )
        selected_st = edited_st[edited_st["Выбрать"] == True]
        st.write(f"Выбрано студентов: **{len(selected_st)}**")
        target_label = st.selectbox(
            "Целевая группа",
            [g for g in group_opts.keys() if g != src_label],
            key="bt_target",
        )
        target_id = group_opts[target_label]
        st.checkbox("Подтверждаю перевод выбранных студентов", key="bulk_confirm_transfer")
        if st.session_state.get("bulk_confirm_transfer") and st.button("Перевести выбранных"):
            ids = [int(x) for x in selected_st["id"].tolist()]
            try:
                result = bulk_ops.bulk_transfer_students(ids, target_id, actor=user)
                st.success(
                    f"Обработано: {result['processed']}, переведено: {result['success']}, ошибок: {result['failed']}"
                )
                if result["errors"]:
                    st.error("Ошибки:")
                    st.dataframe(pd.DataFrame(result["errors"]), use_container_width=True)
            except AppError as error:
                st.error(str(error))


def render_backups():
    user = current_user()
    auth.require_permission(user, "manage_catalogs")
    st.title("Резервные копии")
    if st.button("Создать резервную копию"):
        try:
            info = backup.create_backup(actor=user, label="manual")
            set_message("success", f"Копия создана: {info['filename']} ({info['size']} байт)")
            st.rerun()
        except AppError as error:
            st.error(str(error))

    backups = backup.list_backups()
    if not backups:
        st.info("Резервных копий пока нет.")
        return
    df = pd.DataFrame(
        [
            {
                "Файл": b["filename"],
                "Создана": b["created_at"],
                "Размер, байт": b["size"],
                "Строк": b["rows"],
                "Корректна": b["valid"],
                "Сообщение": b["message"],
            }
            for b in backups
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

    opts = {b["filename"]: b["filename"] for b in backups}
    selected = st.selectbox("Выберите копию", list(opts.keys()))
    col1, col2 = st.columns(2)
    if col1.button("Проверить корректность"):
        ok, msg = backup.verify_backup_file(selected)
        if ok:
            st.success(msg)
        else:
            st.error(msg)
    with col2:
        st.checkbox("Подтверждаю восстановление (текущие данные будут заменены)", key="restore_confirm")
    if st.session_state.get("restore_confirm") and st.button("Восстановить из копии"):
        try:
            res = backup.restore_backup(selected, actor=user, create_safety_copy=True)
            safety_name = res["safety_copy"]["filename"] if res["safety_copy"] else "—"
            set_message(
                "success",
                f"Данные восстановлены из {res['source']}. "
                f"Копия текущего состояния перед восстановлением: {safety_name}",
            )
            st.rerun()
        except AppError as error:
            st.error(str(error))

def main():
    init_state()
    try:
        created = ensure_database()
        row = db.fetch_one("SELECT to_regclass('public.users') AS t")
        if created or not row or row.get("t") is None:
            init_fix.main()
    except StorageError as error:
        st.error(str(error))
        st.stop()
    show_message()
    if st.session_state["user"]:
        try:
            st.session_state["user"] = auth.refresh_user(st.session_state["user"]["id"])
        except AppError as error:
            st.session_state["user"] = None
            set_message("error", str(error))
            st.rerun()
    if not st.session_state["user"]:
        render_login()
        return
    user = current_user()
    unread = notifications.count_unread(user["id"])
    st.sidebar.title("МЕНЮ")
    st.sidebar.write(f"**{user['full_name']}** ({auth.ROLE_LABELS.get(user['role'], user['role'])})")

    pages_by_role = {
        "admin": [
            "Журнал", "Поиск", "Статистика", "Ведомости",
            "Импорт данных", "Массовые операции", "Резервные копии",
            "Администрирование", "Журнал действий", "Уведомления", "Профиль",
        ],
        "teacher": [
            "Журнал", "Поиск", "Статистика", "Ведомости",
            "Массовые операции", "Уведомления", "Профиль",
        ],
        "student": ["Журнал", "Статистика", "Ведомости", "Уведомления", "Профиль"],
    }
    pages = pages_by_role.get(user["role"], ["Уведомления", "Профиль"])
    page = st.sidebar.radio(
        "Раздел",
        pages,
        format_func=lambda p: f"🔔 Уведомления ({unread})" if p == "Уведомления" and unread else p,
    )
    if st.sidebar.button("Выйти"):
        action_log.log_action("logout", "user", user["id"], "success", username=user["username"], user_id=user["id"])
        st.session_state["user"] = None
        st.rerun()
    st.sidebar.divider()
    render_catalog_management()
    if user["role"] == "admin":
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

    if page == "Журнал":
        render_journal()
    elif page == "Поиск":
        render_search()
    elif page == "Статистика":
        render_statistics()
    elif page == "Ведомости":
        render_statements()
    elif page == "Администрирование":
        render_admin_panel()
    elif page == "Журнал действий":
        render_action_log()
    elif page == "Уведомления":
        render_notifications()
    elif page == "Импорт данных":
        render_import()
    elif page == "Массовые операции":
        render_bulk_operations()
    elif page == "Резервные копии":
        render_backups()
    else:
        render_profile()


if __name__ == "__main__":
    main()