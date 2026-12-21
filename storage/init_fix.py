import hashlib
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage import database as db


def hp(p: str) -> str:
    s = secrets.token_hex(16)
    d = hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(s), 120000).hex()
    return f"pbkdf2_sha256$120000${s}${d}"


SQL = """
CREATE TABLE IF NOT EXISTS public.groups (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(50) NOT NULL UNIQUE,
    course integer NOT NULL CHECK (course BETWEEN 1 AND 6),
    admission_year integer NOT NULL
);
CREATE TABLE IF NOT EXISTS public.users (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username varchar(100) NOT NULL UNIQUE,
    password_hash varchar(255) NOT NULL,
    full_name varchar(150) NOT NULL,
    email varchar(150),
    role varchar(30) NOT NULL DEFAULT 'student' CHECK (role IN ('admin','teacher','student')),
    is_active boolean NOT NULL DEFAULT TRUE,
    created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login timestamp
);
CREATE TABLE IF NOT EXISTS public.students (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_id integer NOT NULL,
    full_name varchar(150) NOT NULL,
    student_card_num varchar(30) NOT NULL UNIQUE,
    user_id integer
);
CREATE TABLE IF NOT EXISTS public.subjects (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(150) NOT NULL,
    semester integer NOT NULL CHECK (semester > 0),
    teacher_name varchar(150) NOT NULL,
    teacher_user_id integer
);
CREATE TABLE IF NOT EXISTS public.work_types (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(100) NOT NULL UNIQUE,
    weight numeric(4,2) NOT NULL DEFAULT 1.00 CHECK (weight > 0)
);
CREATE TABLE IF NOT EXISTS public.lessons (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_id integer NOT NULL,
    subject_id integer NOT NULL,
    work_type_id integer NOT NULL,
    lesson_date date NOT NULL DEFAULT CURRENT_DATE,
    topic varchar(255)
);
CREATE TABLE IF NOT EXISTS public.records (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lesson_id integer NOT NULL,
    student_id integer NOT NULL,
    grade smallint,
    attendance char(1),
    CONSTRAINT records_grade_check CHECK (grade IS NULL OR (grade >= 2 AND grade <= 5)),
    CONSTRAINT records_attendance_check CHECK (attendance IS NULL OR attendance IN ('П','Н','У','Б')),
    CONSTRAINT records_lesson_student_key UNIQUE (lesson_id, student_id)
);
CREATE TABLE IF NOT EXISTS public.action_log (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    action_type varchar(50) NOT NULL,
    object_type varchar(50) NOT NULL,
    object_id integer,
    result varchar(255) NOT NULL,
    username varchar(100) NOT NULL DEFAULT 'system',
    user_id integer,
    old_values jsonb,
    new_values jsonb
);
CREATE TABLE IF NOT EXISTS public.notifications (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id integer NOT NULL,
    title varchar(200) NOT NULL,
    message text NOT NULL,
    event_type varchar(50) NOT NULL,
    is_read boolean NOT NULL DEFAULT FALSE,
    created_at timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    related_object_type varchar(50),
    related_object_id integer
);
ALTER TABLE public.students ADD COLUMN IF NOT EXISTS user_id integer;
ALTER TABLE public.subjects ADD COLUMN IF NOT EXISTS teacher_user_id integer;
ALTER TABLE public.action_log ADD COLUMN IF NOT EXISTS user_id integer;
ALTER TABLE public.action_log ALTER COLUMN result TYPE varchar(255);
ALTER TABLE public.records ALTER COLUMN attendance DROP NOT NULL;
ALTER TABLE public.records ALTER COLUMN attendance DROP DEFAULT;
ALTER TABLE public.records DROP CONSTRAINT IF EXISTS records_attendance_check;
ALTER TABLE public.records ADD CONSTRAINT records_attendance_check CHECK (attendance IS NULL OR attendance IN ('П','Н','У','Б'));
ALTER TABLE public.students DROP CONSTRAINT IF EXISTS students_group_id_fkey;
ALTER TABLE public.students ADD CONSTRAINT students_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE RESTRICT;
ALTER TABLE public.students DROP CONSTRAINT IF EXISTS students_user_id_fkey;
ALTER TABLE public.students ADD CONSTRAINT students_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;
ALTER TABLE public.subjects DROP CONSTRAINT IF EXISTS subjects_teacher_user_id_fkey;
ALTER TABLE public.subjects ADD CONSTRAINT subjects_teacher_user_id_fkey FOREIGN KEY (teacher_user_id) REFERENCES public.users(id) ON DELETE SET NULL;
ALTER TABLE public.lessons DROP CONSTRAINT IF EXISTS lessons_group_id_fkey;
ALTER TABLE public.lessons ADD CONSTRAINT lessons_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE RESTRICT;
ALTER TABLE public.lessons DROP CONSTRAINT IF EXISTS lessons_subject_id_fkey;
ALTER TABLE public.lessons ADD CONSTRAINT lessons_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;
ALTER TABLE public.lessons DROP CONSTRAINT IF EXISTS lessons_work_type_id_fkey;
ALTER TABLE public.lessons ADD CONSTRAINT lessons_work_type_id_fkey FOREIGN KEY (work_type_id) REFERENCES public.work_types(id) ON DELETE RESTRICT;
ALTER TABLE public.records DROP CONSTRAINT IF EXISTS records_lesson_id_fkey;
ALTER TABLE public.records ADD CONSTRAINT records_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES public.lessons(id) ON DELETE RESTRICT;
ALTER TABLE public.records DROP CONSTRAINT IF EXISTS records_student_id_fkey;
ALTER TABLE public.records ADD CONSTRAINT records_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;
ALTER TABLE public.action_log DROP CONSTRAINT IF EXISTS action_log_user_id_fkey;
ALTER TABLE public.action_log ADD CONSTRAINT action_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_user_id_fkey;
ALTER TABLE public.notifications ADD CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_students_group ON public.students(group_id);
CREATE INDEX IF NOT EXISTS idx_students_user ON public.students(user_id);
CREATE INDEX IF NOT EXISTS idx_subjects_teacher_user ON public.subjects(teacher_user_id);
CREATE INDEX IF NOT EXISTS idx_lessons_group_subject ON public.lessons(group_id, subject_id);
CREATE INDEX IF NOT EXISTS idx_records_student ON public.records(student_id);
CREATE INDEX IF NOT EXISTS idx_action_log_created ON public.action_log(created_at);
CREATE INDEX IF NOT EXISTS idx_action_log_user ON public.action_log(username, user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON public.notifications(user_id, is_read);
"""


def main() -> None:
    created = db.ensure_database()
    if created:
        print("База данных создана автоматически")

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SQL)

            cur.execute("SELECT COUNT(*) FROM public.users")
            cnt_row = cur.fetchone()
            if cnt_row is None or cnt_row[0] == 0:
                for u, p, f, r in [
                    ("admin", "admin123", "Администратор Системы", "admin"),
                    ("teacher", "teacher123", "Смирнов А.В.", "teacher"),
                    ("student", "student123", "Иванов И.И.", "student"),
                ]:
                    cur.execute(
                        "INSERT INTO public.users(username, password_hash, full_name, role, is_active) "
                        "VALUES (%s,%s,%s,%s,TRUE) ON CONFLICT (username) DO NOTHING",
                        (u, hp(p), f, r),
                    )

            cur.execute("SELECT id FROM public.users WHERE username='teacher'")
            t = cur.fetchone()
            if t:
                cur.execute(
                    "UPDATE public.subjects SET teacher_user_id=%s WHERE name='Базы данных'",
                    (t[0],),
                )

            cur.execute("SELECT id FROM public.users WHERE username='student'")
            s = cur.fetchone()
            if s:
                cur.execute(
                    "UPDATE public.students SET user_id=%s WHERE id=(SELECT MIN(id) FROM public.students)",
                    (s[0],),
                )

    print("DB ready")


if __name__ == "__main__":
    main()