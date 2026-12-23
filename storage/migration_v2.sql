CREATE TABLE IF NOT EXISTS public.users (
    id integer NOT NULL GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username character varying(100) NOT NULL UNIQUE,
    password_hash character varying(255) NOT NULL,
    full_name character varying(150) NOT NULL,
    email character varying(150),
    role character varying(30) DEFAULT 'student'::character varying NOT NULL CHECK (role IN ('admin','teacher','student')),
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    last_login timestamp without time zone
);

ALTER TABLE public.students ADD COLUMN IF NOT EXISTS user_id integer;
ALTER TABLE public.students DROP CONSTRAINT IF EXISTS students_user_id_fkey;
ALTER TABLE public.students ADD CONSTRAINT students_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;

ALTER TABLE public.subjects ADD COLUMN IF NOT EXISTS teacher_user_id integer;
ALTER TABLE public.subjects DROP CONSTRAINT IF EXISTS subjects_teacher_user_id_fkey;
ALTER TABLE public.subjects ADD CONSTRAINT subjects_teacher_user_id_fkey FOREIGN KEY (teacher_user_id) REFERENCES public.users(id) ON DELETE SET NULL;

ALTER TABLE public.action_log ADD COLUMN IF NOT EXISTS user_id integer;
ALTER TABLE public.action_log ALTER COLUMN result TYPE character varying(255);
ALTER TABLE public.action_log DROP CONSTRAINT IF EXISTS action_log_user_id_fkey;
ALTER TABLE public.action_log ADD CONSTRAINT action_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS public.notifications (
    id integer NOT NULL GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id integer NOT NULL,
    title character varying(200) NOT NULL,
    message text NOT NULL,
    event_type character varying(50) NOT NULL,
    is_read boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    related_object_type character varying(50),
    related_object_id integer,
    CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE
);

ALTER TABLE public.records ALTER COLUMN attendance DROP NOT NULL;
ALTER TABLE public.records ALTER COLUMN attendance DROP DEFAULT;
ALTER TABLE public.records DROP CONSTRAINT IF EXISTS records_attendance_check;
ALTER TABLE public.records ADD CONSTRAINT records_attendance_check CHECK (attendance IS NULL OR attendance IN ('П','Н','У','Б'));

CREATE INDEX IF NOT EXISTS idx_students_user ON public.students USING btree (user_id);
CREATE INDEX IF NOT EXISTS idx_subjects_teacher_user ON public.subjects USING btree (teacher_user_id);
CREATE INDEX IF NOT EXISTS idx_action_log_user ON public.action_log USING btree (username, user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON public.notifications USING btree (user_id, is_read);
CREATE INDEX IF NOT EXISTS idx_notifications_created ON public.notifications USING btree (created_at);