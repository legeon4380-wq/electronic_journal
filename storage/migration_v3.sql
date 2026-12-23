ALTER TABLE public.students
    ADD COLUMN IF NOT EXISTS is_archived boolean NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS archived_at timestamp without time zone,
    ADD COLUMN IF NOT EXISTS archived_by integer;

ALTER TABLE public.students
    DROP CONSTRAINT IF EXISTS students_archived_by_fkey;
ALTER TABLE public.students
    ADD CONSTRAINT students_archived_by_fkey
    FOREIGN KEY (archived_by) REFERENCES public.users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_students_archived ON public.students(is_archived);
