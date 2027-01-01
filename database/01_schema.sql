--
-- PostgreSQL database dump
--

\restrict SGWmVjNXaXtXJNfIPpKTc3KRooWLNGZLH7GRg1BAR3JcQbIh8yIHnAzcxsw8THe

-- Dumped from database version 18.4
-- Dumped by pg_dump version 18.4

-- Started on 2026-12-11 15:24:58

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

--
-- TOC entry 12 (class 2615 OID 16666)
-- Name: employee360; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA employee360;


ALTER SCHEMA employee360 OWNER TO postgres;

--
-- TOC entry 283 (class 1255 OID 16970)
-- Name: set_updated_at(); Type: FUNCTION; Schema: employee360; Owner: postgres
--

CREATE FUNCTION employee360.set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;


ALTER FUNCTION employee360.set_updated_at() OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 274 (class 1259 OID 16812)
-- Name: attendance; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.attendance (
    attendance_id bigint NOT NULL,
    employee_id bigint NOT NULL,
    attendance_date date NOT NULL,
    check_in timestamp with time zone,
    check_out timestamp with time zone,
    status character varying(30) NOT NULL,
    remarks text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT chk_attendance_check_times CHECK (((check_in IS NULL) OR (check_out IS NULL) OR (check_out >= check_in))),
    CONSTRAINT chk_attendance_status CHECK (((status)::text = ANY ((ARRAY['Present'::character varying, 'Absent'::character varying, 'Half-day'::character varying, 'Work-from-home'::character varying])::text[])))
);


ALTER TABLE employee360.attendance OWNER TO postgres;

--
-- TOC entry 273 (class 1259 OID 16811)
-- Name: attendance_attendance_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.attendance ALTER COLUMN attendance_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.attendance_attendance_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 282 (class 1259 OID 16933)
-- Name: audit_logs; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.audit_logs (
    audit_id bigint NOT NULL,
    user_id bigint,
    action character varying(100) NOT NULL,
    entity_type character varying(100) NOT NULL,
    entity_id character varying(100),
    details jsonb,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.audit_logs OWNER TO postgres;

--
-- TOC entry 281 (class 1259 OID 16932)
-- Name: audit_logs_audit_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.audit_logs ALTER COLUMN audit_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.audit_logs_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 263 (class 1259 OID 16668)
-- Name: departments; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.departments (
    department_id bigint NOT NULL,
    department_name character varying(100) NOT NULL,
    description text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.departments OWNER TO postgres;

--
-- TOC entry 262 (class 1259 OID 16667)
-- Name: departments_department_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.departments ALTER COLUMN department_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.departments_department_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 265 (class 1259 OID 16686)
-- Name: designations; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.designations (
    designation_id bigint NOT NULL,
    designation_name character varying(100) NOT NULL,
    department_id bigint,
    description text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.designations OWNER TO postgres;

--
-- TOC entry 264 (class 1259 OID 16685)
-- Name: designations_designation_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.designations ALTER COLUMN designation_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.designations_designation_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 267 (class 1259 OID 16709)
-- Name: employees; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.employees (
    employee_id bigint NOT NULL,
    employee_code character varying(30) NOT NULL,
    first_name character varying(100) NOT NULL,
    last_name character varying(100),
    email character varying(255) NOT NULL,
    phone character varying(20),
    department_id bigint NOT NULL,
    designation_id bigint NOT NULL,
    manager_id bigint,
    date_of_joining date NOT NULL,
    employment_type character varying(30) NOT NULL,
    employment_status character varying(30) DEFAULT 'Active'::character varying NOT NULL,
    location character varying(100),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT chk_employee_not_own_manager CHECK (((manager_id IS NULL) OR (manager_id <> employee_id))),
    CONSTRAINT chk_employment_status CHECK (((employment_status)::text = ANY ((ARRAY['Active'::character varying, 'Inactive'::character varying, 'Resigned'::character varying, 'Terminated'::character varying])::text[]))),
    CONSTRAINT chk_employment_type CHECK (((employment_type)::text = ANY ((ARRAY['Full-time'::character varying, 'Part-time'::character varying, 'Contract'::character varying, 'Intern'::character varying])::text[])))
);


ALTER TABLE employee360.employees OWNER TO postgres;

--
-- TOC entry 266 (class 1259 OID 16708)
-- Name: employees_employee_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.employees ALTER COLUMN employee_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.employees_employee_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 278 (class 1259 OID 16858)
-- Name: leave_balances; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.leave_balances (
    balance_id bigint NOT NULL,
    employee_id bigint NOT NULL,
    leave_type_id bigint NOT NULL,
    calendar_year integer NOT NULL,
    allocated_days numeric(6,2) DEFAULT 0 NOT NULL,
    carried_forward_days numeric(6,2) DEFAULT 0 NOT NULL,
    used_days numeric(6,2) DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT chk_leave_allocated_days CHECK ((allocated_days >= (0)::numeric)),
    CONSTRAINT chk_leave_calendar_year CHECK (((calendar_year >= 2000) AND (calendar_year <= 2100))),
    CONSTRAINT chk_leave_carried_days CHECK ((carried_forward_days >= (0)::numeric)),
    CONSTRAINT chk_leave_used_days CHECK (((used_days >= (0)::numeric) AND (used_days <= (allocated_days + carried_forward_days))))
);


ALTER TABLE employee360.leave_balances OWNER TO postgres;

--
-- TOC entry 277 (class 1259 OID 16857)
-- Name: leave_balances_balance_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.leave_balances ALTER COLUMN balance_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.leave_balances_balance_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 280 (class 1259 OID 16892)
-- Name: leave_requests; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.leave_requests (
    leave_request_id bigint NOT NULL,
    employee_id bigint NOT NULL,
    leave_type_id bigint NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    requested_days numeric(6,2) NOT NULL,
    reason text NOT NULL,
    status character varying(30) DEFAULT 'Pending'::character varying NOT NULL,
    reviewed_by bigint,
    reviewed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT chk_leave_approval_review CHECK ((((status)::text <> ALL ((ARRAY['Approved'::character varying, 'Rejected'::character varying])::text[])) OR ((reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL)))),
    CONSTRAINT chk_leave_request_dates CHECK ((start_date <= end_date)),
    CONSTRAINT chk_leave_request_status CHECK (((status)::text = ANY ((ARRAY['Pending'::character varying, 'Approved'::character varying, 'Rejected'::character varying, 'Cancelled'::character varying])::text[]))),
    CONSTRAINT chk_leave_review_details CHECK ((((reviewed_by IS NULL) AND (reviewed_at IS NULL)) OR ((reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL)))),
    CONSTRAINT chk_requested_days CHECK ((requested_days > (0)::numeric))
);


ALTER TABLE employee360.leave_requests OWNER TO postgres;

--
-- TOC entry 279 (class 1259 OID 16891)
-- Name: leave_requests_leave_request_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.leave_requests ALTER COLUMN leave_request_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.leave_requests_leave_request_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 276 (class 1259 OID 16837)
-- Name: leave_types; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.leave_types (
    leave_type_id bigint NOT NULL,
    leave_name character varying(100) NOT NULL,
    description text,
    is_paid boolean DEFAULT true NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.leave_types OWNER TO postgres;

--
-- TOC entry 275 (class 1259 OID 16836)
-- Name: leave_types_leave_type_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.leave_types ALTER COLUMN leave_type_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.leave_types_leave_type_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 271 (class 1259 OID 16779)
-- Name: roles; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.roles (
    role_id bigint NOT NULL,
    role_name character varying(50) NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.roles OWNER TO postgres;

--
-- TOC entry 270 (class 1259 OID 16778)
-- Name: roles_role_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.roles ALTER COLUMN role_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.roles_role_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 272 (class 1259 OID 16792)
-- Name: user_roles; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.user_roles (
    user_id bigint NOT NULL,
    role_id bigint NOT NULL,
    assigned_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.user_roles OWNER TO postgres;

--
-- TOC entry 269 (class 1259 OID 16753)
-- Name: users; Type: TABLE; Schema: employee360; Owner: postgres
--

CREATE TABLE employee360.users (
    user_id bigint NOT NULL,
    employee_id bigint,
    username character varying(100) NOT NULL,
    password_hash text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    last_login_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE employee360.users OWNER TO postgres;

--
-- TOC entry 268 (class 1259 OID 16752)
-- Name: users_user_id_seq; Type: SEQUENCE; Schema: employee360; Owner: postgres
--

ALTER TABLE employee360.users ALTER COLUMN user_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME employee360.users_user_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 5096 (class 2606 OID 16828)
-- Name: attendance attendance_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.attendance
    ADD CONSTRAINT attendance_pkey PRIMARY KEY (attendance_id);


--
-- TOC entry 5119 (class 2606 OID 16944)
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (audit_id);


--
-- TOC entry 5062 (class 2606 OID 16684)
-- Name: departments departments_department_name_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.departments
    ADD CONSTRAINT departments_department_name_key UNIQUE (department_name);


--
-- TOC entry 5064 (class 2606 OID 16682)
-- Name: departments departments_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.departments
    ADD CONSTRAINT departments_pkey PRIMARY KEY (department_id);


--
-- TOC entry 5066 (class 2606 OID 16700)
-- Name: designations designations_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.designations
    ADD CONSTRAINT designations_pkey PRIMARY KEY (designation_id);


--
-- TOC entry 5071 (class 2606 OID 16734)
-- Name: employees employees_employee_code_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT employees_employee_code_key UNIQUE (employee_code);


--
-- TOC entry 5073 (class 2606 OID 16732)
-- Name: employees employees_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT employees_pkey PRIMARY KEY (employee_id);


--
-- TOC entry 5109 (class 2606 OID 16878)
-- Name: leave_balances leave_balances_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_balances
    ADD CONSTRAINT leave_balances_pkey PRIMARY KEY (balance_id);


--
-- TOC entry 5117 (class 2606 OID 16916)
-- Name: leave_requests leave_requests_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_requests
    ADD CONSTRAINT leave_requests_pkey PRIMARY KEY (leave_request_id);


--
-- TOC entry 5103 (class 2606 OID 16855)
-- Name: leave_types leave_types_leave_name_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_types
    ADD CONSTRAINT leave_types_leave_name_key UNIQUE (leave_name);


--
-- TOC entry 5105 (class 2606 OID 16853)
-- Name: leave_types leave_types_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_types
    ADD CONSTRAINT leave_types_pkey PRIMARY KEY (leave_type_id);


--
-- TOC entry 5094 (class 2606 OID 16800)
-- Name: user_roles pk_user_roles; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.user_roles
    ADD CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role_id);


--
-- TOC entry 5089 (class 2606 OID 16789)
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (role_id);


--
-- TOC entry 5091 (class 2606 OID 16791)
-- Name: roles roles_role_name_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.roles
    ADD CONSTRAINT roles_role_name_key UNIQUE (role_name);


--
-- TOC entry 5069 (class 2606 OID 16702)
-- Name: designations uq_designation_department; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.designations
    ADD CONSTRAINT uq_designation_department UNIQUE (designation_name, department_id);


--
-- TOC entry 5101 (class 2606 OID 16830)
-- Name: attendance uq_employee_attendance_date; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.attendance
    ADD CONSTRAINT uq_employee_attendance_date UNIQUE (employee_id, attendance_date);


--
-- TOC entry 5111 (class 2606 OID 16880)
-- Name: leave_balances uq_employee_leave_year; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_balances
    ADD CONSTRAINT uq_employee_leave_year UNIQUE (employee_id, leave_type_id, calendar_year);


--
-- TOC entry 5081 (class 2606 OID 16736)
-- Name: employees uq_employees_email; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT uq_employees_email UNIQUE (email);


--
-- TOC entry 5083 (class 2606 OID 16770)
-- Name: users users_employee_id_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.users
    ADD CONSTRAINT users_employee_id_key UNIQUE (employee_id);


--
-- TOC entry 5085 (class 2606 OID 16768)
-- Name: users users_pkey; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (user_id);


--
-- TOC entry 5087 (class 2606 OID 16772)
-- Name: users users_username_key; Type: CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- TOC entry 5097 (class 1259 OID 16958)
-- Name: idx_attendance_date; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_attendance_date ON employee360.attendance USING btree (attendance_date);


--
-- TOC entry 5098 (class 1259 OID 16959)
-- Name: idx_attendance_employee_date; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_attendance_employee_date ON employee360.attendance USING btree (employee_id, attendance_date);


--
-- TOC entry 5099 (class 1259 OID 16960)
-- Name: idx_attendance_status_date; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_attendance_status_date ON employee360.attendance USING btree (status, attendance_date);


--
-- TOC entry 5120 (class 1259 OID 16969)
-- Name: idx_audit_logs_created; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_audit_logs_created ON employee360.audit_logs USING btree (created_at DESC);


--
-- TOC entry 5121 (class 1259 OID 16968)
-- Name: idx_audit_logs_entity; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_audit_logs_entity ON employee360.audit_logs USING btree (entity_type, entity_id);


--
-- TOC entry 5122 (class 1259 OID 16967)
-- Name: idx_audit_logs_user_created; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_audit_logs_user_created ON employee360.audit_logs USING btree (user_id, created_at DESC);


--
-- TOC entry 5067 (class 1259 OID 16956)
-- Name: idx_designations_department; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_designations_department ON employee360.designations USING btree (department_id);


--
-- TOC entry 5074 (class 1259 OID 16950)
-- Name: idx_employees_department; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_employees_department ON employee360.employees USING btree (department_id);


--
-- TOC entry 5075 (class 1259 OID 16951)
-- Name: idx_employees_designation; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_employees_designation ON employee360.employees USING btree (designation_id);


--
-- TOC entry 5076 (class 1259 OID 16955)
-- Name: idx_employees_email_lower; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE UNIQUE INDEX idx_employees_email_lower ON employee360.employees USING btree (lower((email)::text));


--
-- TOC entry 5077 (class 1259 OID 16954)
-- Name: idx_employees_joining_date; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_employees_joining_date ON employee360.employees USING btree (date_of_joining);


--
-- TOC entry 5078 (class 1259 OID 16952)
-- Name: idx_employees_manager; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_employees_manager ON employee360.employees USING btree (manager_id);


--
-- TOC entry 5079 (class 1259 OID 16953)
-- Name: idx_employees_status; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_employees_status ON employee360.employees USING btree (employment_status);


--
-- TOC entry 5106 (class 1259 OID 16961)
-- Name: idx_leave_balances_employee; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_balances_employee ON employee360.leave_balances USING btree (employee_id);


--
-- TOC entry 5107 (class 1259 OID 16962)
-- Name: idx_leave_balances_year; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_balances_year ON employee360.leave_balances USING btree (calendar_year);


--
-- TOC entry 5112 (class 1259 OID 16964)
-- Name: idx_leave_requests_dates; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_requests_dates ON employee360.leave_requests USING btree (start_date, end_date);


--
-- TOC entry 5113 (class 1259 OID 16963)
-- Name: idx_leave_requests_employee_status; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_requests_employee_status ON employee360.leave_requests USING btree (employee_id, status);


--
-- TOC entry 5114 (class 1259 OID 16966)
-- Name: idx_leave_requests_reviewer; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_requests_reviewer ON employee360.leave_requests USING btree (reviewed_by);


--
-- TOC entry 5115 (class 1259 OID 16965)
-- Name: idx_leave_requests_status; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_leave_requests_status ON employee360.leave_requests USING btree (status);


--
-- TOC entry 5092 (class 1259 OID 16957)
-- Name: idx_user_roles_role; Type: INDEX; Schema: employee360; Owner: postgres
--

CREATE INDEX idx_user_roles_role ON employee360.user_roles USING btree (role_id);


--
-- TOC entry 5141 (class 2620 OID 16975)
-- Name: attendance trg_attendance_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_attendance_updated_at BEFORE UPDATE ON employee360.attendance FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5137 (class 2620 OID 16971)
-- Name: departments trg_departments_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_departments_updated_at BEFORE UPDATE ON employee360.departments FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5138 (class 2620 OID 16972)
-- Name: designations trg_designations_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_designations_updated_at BEFORE UPDATE ON employee360.designations FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5139 (class 2620 OID 16973)
-- Name: employees trg_employees_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_employees_updated_at BEFORE UPDATE ON employee360.employees FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5143 (class 2620 OID 16977)
-- Name: leave_balances trg_leave_balances_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_leave_balances_updated_at BEFORE UPDATE ON employee360.leave_balances FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5144 (class 2620 OID 16978)
-- Name: leave_requests trg_leave_requests_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_leave_requests_updated_at BEFORE UPDATE ON employee360.leave_requests FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5142 (class 2620 OID 16976)
-- Name: leave_types trg_leave_types_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_leave_types_updated_at BEFORE UPDATE ON employee360.leave_types FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5140 (class 2620 OID 16974)
-- Name: users trg_users_updated_at; Type: TRIGGER; Schema: employee360; Owner: postgres
--

CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON employee360.users FOR EACH ROW EXECUTE FUNCTION employee360.set_updated_at();


--
-- TOC entry 5130 (class 2606 OID 16831)
-- Name: attendance fk_attendance_employee; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.attendance
    ADD CONSTRAINT fk_attendance_employee FOREIGN KEY (employee_id) REFERENCES employee360.employees(employee_id) ON DELETE RESTRICT;


--
-- TOC entry 5136 (class 2606 OID 16945)
-- Name: audit_logs fk_audit_logs_user; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.audit_logs
    ADD CONSTRAINT fk_audit_logs_user FOREIGN KEY (user_id) REFERENCES employee360.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5123 (class 2606 OID 16703)
-- Name: designations fk_designations_department; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.designations
    ADD CONSTRAINT fk_designations_department FOREIGN KEY (department_id) REFERENCES employee360.departments(department_id) ON DELETE RESTRICT;


--
-- TOC entry 5124 (class 2606 OID 16737)
-- Name: employees fk_employees_department; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT fk_employees_department FOREIGN KEY (department_id) REFERENCES employee360.departments(department_id) ON DELETE RESTRICT;


--
-- TOC entry 5125 (class 2606 OID 16742)
-- Name: employees fk_employees_designation; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT fk_employees_designation FOREIGN KEY (designation_id) REFERENCES employee360.designations(designation_id) ON DELETE RESTRICT;


--
-- TOC entry 5126 (class 2606 OID 16747)
-- Name: employees fk_employees_manager; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.employees
    ADD CONSTRAINT fk_employees_manager FOREIGN KEY (manager_id) REFERENCES employee360.employees(employee_id) ON DELETE RESTRICT;


--
-- TOC entry 5131 (class 2606 OID 16881)
-- Name: leave_balances fk_leave_balances_employee; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_balances
    ADD CONSTRAINT fk_leave_balances_employee FOREIGN KEY (employee_id) REFERENCES employee360.employees(employee_id) ON DELETE RESTRICT;


--
-- TOC entry 5132 (class 2606 OID 16886)
-- Name: leave_balances fk_leave_balances_type; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_balances
    ADD CONSTRAINT fk_leave_balances_type FOREIGN KEY (leave_type_id) REFERENCES employee360.leave_types(leave_type_id) ON DELETE RESTRICT;


--
-- TOC entry 5133 (class 2606 OID 16917)
-- Name: leave_requests fk_leave_requests_employee; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_requests
    ADD CONSTRAINT fk_leave_requests_employee FOREIGN KEY (employee_id) REFERENCES employee360.employees(employee_id) ON DELETE RESTRICT;


--
-- TOC entry 5134 (class 2606 OID 16927)
-- Name: leave_requests fk_leave_requests_reviewer; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_requests
    ADD CONSTRAINT fk_leave_requests_reviewer FOREIGN KEY (reviewed_by) REFERENCES employee360.users(user_id) ON DELETE RESTRICT;


--
-- TOC entry 5135 (class 2606 OID 16922)
-- Name: leave_requests fk_leave_requests_type; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.leave_requests
    ADD CONSTRAINT fk_leave_requests_type FOREIGN KEY (leave_type_id) REFERENCES employee360.leave_types(leave_type_id) ON DELETE RESTRICT;


--
-- TOC entry 5128 (class 2606 OID 16806)
-- Name: user_roles fk_user_roles_role; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.user_roles
    ADD CONSTRAINT fk_user_roles_role FOREIGN KEY (role_id) REFERENCES employee360.roles(role_id) ON DELETE RESTRICT;


--
-- TOC entry 5129 (class 2606 OID 16801)
-- Name: user_roles fk_user_roles_user; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.user_roles
    ADD CONSTRAINT fk_user_roles_user FOREIGN KEY (user_id) REFERENCES employee360.users(user_id) ON DELETE CASCADE;


--
-- TOC entry 5127 (class 2606 OID 16773)
-- Name: users fk_users_employee; Type: FK CONSTRAINT; Schema: employee360; Owner: postgres
--

ALTER TABLE ONLY employee360.users
    ADD CONSTRAINT fk_users_employee FOREIGN KEY (employee_id) REFERENCES employee360.employees(employee_id) ON DELETE RESTRICT;


-- Completed on 2026-12-11 15:24:58

--
-- PostgreSQL database dump complete
--

\unrestrict SGWmVjNXaXtXJNfIPpKTc3KRooWLNGZLH7GRg1BAR3JcQbIh8yIHnAzcxsw8THe

