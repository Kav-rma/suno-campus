-- ===========================================================================
-- SunoCampus - MySQL schema
-- ---------------------------------------------------------------------------
-- This is the relational schema that Django's migrations produce on MySQL.
-- Django creates these tables for you (python manage.py migrate); this file
-- exists so the design can be read, reviewed and included in the project
-- report without having to read Python migration files.
--
-- Django's own housekeeping tables (auth_group, auth_permission,
-- django_session, django_migrations, django_admin_log, django_content_type)
-- are created automatically and are not repeated here.
-- ===========================================================================

CREATE DATABASE IF NOT EXISTS sunocampus_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE sunocampus_db;


-- ---------------------------------------------------------------------------
-- 1. DEPARTMENT
--    A functional unit that owns categories and employs staff.
-- ---------------------------------------------------------------------------
CREATE TABLE accounts_department (
    id          BIGINT       NOT NULL AUTO_INCREMENT,
    name        VARCHAR(100) NOT NULL,
    code        VARCHAR(10)  NOT NULL,
    description LONGTEXT     NOT NULL,
    is_active   TINYINT(1)   NOT NULL DEFAULT 1,
    created_at  DATETIME(6)  NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_department_name (name),
    UNIQUE KEY uq_department_code (code)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 2. USER
--    One table for all three roles. `role` is what separates them.
--    `password` stores a PBKDF2 hash - never the password itself.
-- ---------------------------------------------------------------------------
CREATE TABLE accounts_user (
    id           BIGINT       NOT NULL AUTO_INCREMENT,
    password     VARCHAR(128) NOT NULL,
    last_login   DATETIME(6)  NULL,
    is_superuser TINYINT(1)   NOT NULL DEFAULT 0,
    username     VARCHAR(150) NOT NULL,
    first_name   VARCHAR(150) NOT NULL,
    last_name    VARCHAR(150) NOT NULL,
    email        VARCHAR(254) NOT NULL,
    is_staff     TINYINT(1)   NOT NULL DEFAULT 0,   -- Django admin access
    is_active    TINYINT(1)   NOT NULL DEFAULT 1,
    date_joined  DATETIME(6)  NOT NULL,
    role         VARCHAR(10)  NOT NULL DEFAULT 'STUDENT',
    phone        VARCHAR(15)  NOT NULL,
    created_at   DATETIME(6)  NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_user_username (username),
    UNIQUE KEY uq_user_email (email),
    KEY ix_user_role (role)
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 3. STUDENT PROFILE   (1-to-1 with USER)
--    Kept separate so the user table has no columns that are NULL for staff.
-- ---------------------------------------------------------------------------
CREATE TABLE accounts_studentprofile (
    id            BIGINT      NOT NULL AUTO_INCREMENT,
    roll_number   VARCHAR(20) NOT NULL,
    course        VARCHAR(100) NOT NULL,
    year_of_study SMALLINT UNSIGNED NULL,
    hostel_block  VARCHAR(50) NOT NULL,
    room_number   VARCHAR(20) NOT NULL,
    user_id       BIGINT      NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_studentprofile_roll (roll_number),
    UNIQUE KEY uq_studentprofile_user (user_id),
    CONSTRAINT fk_studentprofile_user
        FOREIGN KEY (user_id) REFERENCES accounts_user (id)
        ON DELETE CASCADE
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 4. STAFF PROFILE   (1-to-1 with USER, many-to-1 with DEPARTMENT)
-- ---------------------------------------------------------------------------
CREATE TABLE accounts_staffprofile (
    id            BIGINT       NOT NULL AUTO_INCREMENT,
    employee_id   VARCHAR(20)  NOT NULL,
    designation   VARCHAR(100) NOT NULL,
    department_id BIGINT       NOT NULL,
    user_id       BIGINT       NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_staffprofile_employee (employee_id),
    UNIQUE KEY uq_staffprofile_user (user_id),
    KEY ix_staffprofile_department (department_id),
    CONSTRAINT fk_staffprofile_user
        FOREIGN KEY (user_id) REFERENCES accounts_user (id)
        ON DELETE CASCADE,
    -- RESTRICT = a department that still has staff cannot be deleted.
    CONSTRAINT fk_staffprofile_department
        FOREIGN KEY (department_id) REFERENCES accounts_department (id)
        ON DELETE RESTRICT
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 5. CATEGORY
--    Routes a complaint to a department and sets its starting priority.
-- ---------------------------------------------------------------------------
CREATE TABLE complaints_category (
    id               BIGINT       NOT NULL AUTO_INCREMENT,
    name             VARCHAR(100) NOT NULL,
    description      LONGTEXT     NOT NULL,
    icon             VARCHAR(40)  NOT NULL DEFAULT 'bi-exclamation-circle',
    default_priority VARCHAR(10)  NOT NULL DEFAULT 'MEDIUM',
    is_active        TINYINT(1)   NOT NULL DEFAULT 1,
    department_id    BIGINT       NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_category_name (name),
    KEY ix_category_department (department_id),
    CONSTRAINT fk_category_department
        FOREIGN KEY (department_id) REFERENCES accounts_department (id)
        ON DELETE RESTRICT
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 6. COMPLAINT   (the central table)
--
--    status   : where the complaint is in its lifecycle
--    priority : how urgent it is
--    assigned_to_id : WHO is responsible right now  <- the accountability field
--
--    ON DELETE rules, and why each one was chosen:
--      student_id     CASCADE   - a deleted student's complaints go with them
--      category_id    RESTRICT  - a category in use must not be deleted
--      assigned_to_id SET NULL  - staff can leave; the complaint must survive
-- ---------------------------------------------------------------------------
CREATE TABLE complaints_complaint (
    id              BIGINT       NOT NULL AUTO_INCREMENT,
    reference       VARCHAR(20)  NOT NULL,      -- e.g. SC-2026-000042
    title           VARCHAR(150) NOT NULL,
    description     LONGTEXT     NOT NULL,
    location        VARCHAR(200) NOT NULL,
    image           VARCHAR(100) NULL,          -- path under MEDIA_ROOT
    status          VARCHAR(15)  NOT NULL DEFAULT 'NEW',
    priority        VARCHAR(10)  NOT NULL DEFAULT 'MEDIUM',
    resolution_note LONGTEXT     NOT NULL,
    created_at      DATETIME(6)  NOT NULL,
    updated_at      DATETIME(6)  NOT NULL,
    assigned_at     DATETIME(6)  NULL,
    resolved_at     DATETIME(6)  NULL,
    closed_at       DATETIME(6)  NULL,
    student_id      BIGINT       NOT NULL,
    category_id     BIGINT       NOT NULL,
    assigned_to_id  BIGINT       NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_complaint_reference (reference),
    KEY ix_complaint_status (status),
    KEY ix_complaint_priority (priority),
    KEY ix_complaint_created (created_at),
    KEY ix_complaint_student (student_id),
    KEY ix_complaint_category (category_id),
    KEY ix_complaint_assigned (assigned_to_id),
    -- Composite indexes matching the queries the dashboards actually run.
    KEY ix_complaint_status_priority (status, priority),
    KEY ix_complaint_student_status (student_id, status),
    CONSTRAINT fk_complaint_student
        FOREIGN KEY (student_id) REFERENCES accounts_user (id)
        ON DELETE CASCADE,
    CONSTRAINT fk_complaint_category
        FOREIGN KEY (category_id) REFERENCES complaints_category (id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_complaint_assigned_to
        FOREIGN KEY (assigned_to_id) REFERENCES accounts_user (id)
        ON DELETE SET NULL
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 7. STATUS HISTORY   (the audit log)
--    One row per status change. Append-only: never updated, never deleted.
--    This is the table that answers "who did what, and when".
-- ---------------------------------------------------------------------------
CREATE TABLE complaints_statushistory (
    id            BIGINT      NOT NULL AUTO_INCREMENT,
    old_status    VARCHAR(15) NOT NULL,
    new_status    VARCHAR(15) NOT NULL,
    note          LONGTEXT    NOT NULL,
    created_at    DATETIME(6) NOT NULL,
    complaint_id  BIGINT      NOT NULL,
    changed_by_id BIGINT      NULL,
    PRIMARY KEY (id),
    KEY ix_history_complaint (complaint_id),
    KEY ix_history_changed_by (changed_by_id),
    CONSTRAINT fk_history_complaint
        FOREIGN KEY (complaint_id) REFERENCES complaints_complaint (id)
        ON DELETE CASCADE,
    -- SET NULL: if the person who made the change is deleted, the FACT that the
    -- change happened must still remain in the log.
    CONSTRAINT fk_history_changed_by
        FOREIGN KEY (changed_by_id) REFERENCES accounts_user (id)
        ON DELETE SET NULL
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 8. FEEDBACK   (1-to-1 with COMPLAINT)
--    UNIQUE on complaint_id is what enforces "rate it exactly once".
-- ---------------------------------------------------------------------------
CREATE TABLE complaints_feedback (
    id           BIGINT      NOT NULL AUTO_INCREMENT,
    rating       SMALLINT UNSIGNED NOT NULL,   -- 1..5, checked in the app layer
    comment      LONGTEXT    NOT NULL,
    created_at   DATETIME(6) NOT NULL,
    complaint_id BIGINT      NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_feedback_complaint (complaint_id),
    CONSTRAINT fk_feedback_complaint
        FOREIGN KEY (complaint_id) REFERENCES complaints_complaint (id)
        ON DELETE CASCADE
) ENGINE=InnoDB;


-- ---------------------------------------------------------------------------
-- 9. NOTIFICATION
--    In-app messages. No email or SMS: no external service is required.
-- ---------------------------------------------------------------------------
CREATE TABLE complaints_notification (
    id           BIGINT       NOT NULL AUTO_INCREMENT,
    message      VARCHAR(255) NOT NULL,
    is_read      TINYINT(1)   NOT NULL DEFAULT 0,
    created_at   DATETIME(6)  NOT NULL,
    user_id      BIGINT       NOT NULL,
    complaint_id BIGINT       NULL,
    PRIMARY KEY (id),
    KEY ix_notification_user (user_id),
    KEY ix_notification_is_read (is_read),
    KEY ix_notification_complaint (complaint_id),
    CONSTRAINT fk_notification_user
        FOREIGN KEY (user_id) REFERENCES accounts_user (id)
        ON DELETE CASCADE,
    CONSTRAINT fk_notification_complaint
        FOREIGN KEY (complaint_id) REFERENCES complaints_complaint (id)
        ON DELETE CASCADE
) ENGINE=InnoDB;


-- ===========================================================================
-- SAMPLE QUERIES
-- The ORM writes SQL like this. Useful for the report and for the viva, where
-- you may be asked to write the raw SQL behind a dashboard number.
-- ===========================================================================

-- How many complaints are in each status?
-- SELECT status, COUNT(*) AS n
-- FROM complaints_complaint
-- GROUP BY status;

-- Which department has the largest open backlog?
-- SELECT d.name, COUNT(*) AS open_complaints
-- FROM complaints_complaint c
-- JOIN complaints_category cat ON cat.id = c.category_id
-- JOIN accounts_department d   ON d.id   = cat.department_id
-- WHERE c.status IN ('NEW', 'ASSIGNED', 'IN_PROGRESS')
-- GROUP BY d.name
-- ORDER BY open_complaints DESC;

-- Average resolution time in hours.
-- SELECT AVG(TIMESTAMPDIFF(HOUR, created_at, resolved_at)) AS avg_hours
-- FROM complaints_complaint
-- WHERE resolved_at IS NOT NULL;

-- Full audit trail of one complaint.
-- SELECT h.created_at, h.old_status, h.new_status, u.username, h.note
-- FROM complaints_statushistory h
-- LEFT JOIN accounts_user u ON u.id = h.changed_by_id
-- WHERE h.complaint_id = (
--     SELECT id FROM complaints_complaint WHERE reference = 'SC-2026-000001'
-- )
-- ORDER BY h.created_at;

-- Average student rating per staff member.
-- SELECT u.username, ROUND(AVG(f.rating), 2) AS avg_rating, COUNT(*) AS reviews
-- FROM complaints_feedback f
-- JOIN complaints_complaint c ON c.id = f.complaint_id
-- JOIN accounts_user u        ON u.id = c.assigned_to_id
-- GROUP BY u.username
-- ORDER BY avg_rating DESC;
