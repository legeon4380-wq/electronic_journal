--
-- PostgreSQL database dump
--

\restrict BRLI12owYoq8MfESJgo6SSmlbmHdo082tyjuBGuzcPECEy18IlZHbbj60oLJpCE

-- Dumped from database version 18.6
-- Dumped by pg_dump version 19.0

-- Started on 2026-12-14 13:48:55

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

CREATE TABLE public.groups (
    id integer NOT NULL,
    name character varying(50) NOT NULL,
    course integer NOT NULL,
    admission_year integer NOT NULL,
    CONSTRAINT groups_course_check CHECK (((course >= 1) AND (course <= 6)))
);

ALTER TABLE public.groups OWNER TO postgres;

ALTER TABLE public.groups ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.groups_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.lessons (
    id integer NOT NULL,
    group_id integer NOT NULL,
    subject_id integer NOT NULL,
    work_type_id integer NOT NULL,
    lesson_date date DEFAULT CURRENT_DATE NOT NULL,
    topic character varying(255)
);

ALTER TABLE public.lessons OWNER TO postgres;

ALTER TABLE public.lessons ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.lessons_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.records (
    id integer NOT NULL,
    lesson_id integer NOT NULL,
    student_id integer NOT NULL,
    grade smallint,
    attendance character(1) DEFAULT 'П'::bpchar NOT NULL,
    CONSTRAINT records_attendance_check CHECK ((attendance = ANY (ARRAY['П'::bpchar, 'Н'::bpchar, 'У'::bpchar, 'Б'::bpchar]))),
    CONSTRAINT records_grade_check CHECK (((grade >= 2) AND (grade <= 5)))
);

ALTER TABLE public.records OWNER TO postgres;

ALTER TABLE public.records ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.records_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.students (
    id integer NOT NULL,
    group_id integer NOT NULL,
    full_name character varying(150) NOT NULL,
    student_card_num character varying(30) NOT NULL
);

ALTER TABLE public.students OWNER TO postgres;

ALTER TABLE public.students ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.students_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.subjects (
    id integer NOT NULL,
    name character varying(150) NOT NULL,
    semester integer NOT NULL,
    teacher_name character varying(150) NOT NULL,
    CONSTRAINT subjects_semester_check CHECK ((semester > 0))
);

ALTER TABLE public.subjects OWNER TO postgres;

ALTER TABLE public.subjects ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.subjects_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.work_types (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    weight numeric(4,2) DEFAULT 1.00 NOT NULL,
    CONSTRAINT work_types_weight_check CHECK ((weight > (0)::numeric))
);

ALTER TABLE public.work_types OWNER TO postgres;

ALTER TABLE public.work_types ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.work_types_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.action_log (
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    action_type character varying(50) NOT NULL,
    object_type character varying(50) NOT NULL,
    object_id integer,
    result character varying(30) NOT NULL,
    username character varying(100) DEFAULT 'system'::character varying NOT NULL,
    old_values jsonb,
    new_values jsonb
);

ALTER TABLE public.action_log OWNER TO postgres;

ALTER TABLE public.action_log ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.action_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

COPY public.groups (id, name, course, admission_year) FROM stdin;
\.

COPY public.lessons (id, group_id, subject_id, work_type_id, lesson_date, topic) FROM stdin;
\.

COPY public.records (id, lesson_id, student_id, grade, attendance) FROM stdin;
\.

COPY public.students (id, group_id, full_name, student_card_num) FROM stdin;
\.

COPY public.subjects (id, name, semester, teacher_name) FROM stdin;
\.

COPY public.work_types (id, name, weight) FROM stdin;
\.

COPY public.action_log (id, created_at, action_type, object_type, object_id, result, username, old_values, new_values) FROM stdin;
\.

SELECT pg_catalog.setval('public.groups_id_seq', 1, false);

SELECT pg_catalog.setval('public.lessons_id_seq', 1, false);

SELECT pg_catalog.setval('public.records_id_seq', 1, false);

SELECT pg_catalog.setval('public.students_id_seq', 1, false);

SELECT pg_catalog.setval('public.subjects_id_seq', 1, false);

SELECT pg_catalog.setval('public.work_types_id_seq', 1, false);

SELECT pg_catalog.setval('public.action_log_id_seq', 1, false);

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_name_key UNIQUE (name);

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.lessons
    ADD CONSTRAINT lessons_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.records
    ADD CONSTRAINT records_lesson_id_student_id_key UNIQUE (lesson_id, student_id);

ALTER TABLE ONLY public.records
    ADD CONSTRAINT records_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_student_card_num_key UNIQUE (student_card_num);

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.work_types
    ADD CONSTRAINT work_types_name_key UNIQUE (name);

ALTER TABLE ONLY public.work_types
    ADD CONSTRAINT work_types_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.action_log
    ADD CONSTRAINT action_log_pkey PRIMARY KEY (id);

CREATE INDEX idx_lessons_group_subject ON public.lessons USING btree (group_id, subject_id);

CREATE INDEX idx_records_student ON public.records USING btree (student_id);

CREATE INDEX idx_students_group ON public.students USING btree (group_id);

CREATE INDEX idx_action_log_created ON public.action_log USING btree (created_at);

CREATE INDEX idx_action_log_object ON public.action_log USING btree (object_type, object_id);

CREATE INDEX idx_action_log_action ON public.action_log USING btree (action_type);

ALTER TABLE ONLY public.lessons
    ADD CONSTRAINT lessons_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.lessons
    ADD CONSTRAINT lessons_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.lessons
    ADD CONSTRAINT lessons_work_type_id_fkey FOREIGN KEY (work_type_id) REFERENCES public.work_types(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.records
    ADD CONSTRAINT records_lesson_id_fkey FOREIGN KEY (lesson_id) REFERENCES public.lessons(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.records
    ADD CONSTRAINT records_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.students
    ADD CONSTRAINT students_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE RESTRICT;

\unrestrict BRLI12owYoq8MfESJgo6SSmlbmHdo082tyjuBGuzcPECEy18IlZHbbj60oLJpCE