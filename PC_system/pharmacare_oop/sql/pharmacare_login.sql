/*
================================================================================
 PharmaCare - LOGIN SYSTEM (run AFTER sql/pharmacare_schema.sql, same database)
--------------------------------------------------------------------------------
 Adds ONE table, app_users, that stores the application's login accounts.
   * Every account belongs to one existing staff member (staff_id), so the
     staff member's job_role (Manager, Pharmacist, ...) decides what the user may do.
   * Passwords are NEVER stored. Only a salted PBKDF2-SHA256 hash is stored
     (created by the Python application, format: pbkdf2_sha256$iterations$salt$hash).
   * After 5 wrong passwords an account is locked for 15 minutes.
 No sample account is inserted: the first time the application starts and the
 table is empty, it asks for the first Manager account to be created.
 This script is re-runnable (it only drops/creates app_users).
================================================================================
*/

DROP TABLE IF EXISTS app_users CASCADE;

CREATE TABLE app_users (
    user_id         SERIAL       PRIMARY KEY,
    staff_id        INT          NOT NULL
                    REFERENCES staff(staff_id) ON UPDATE CASCADE ON DELETE CASCADE,
    username        VARCHAR(30)  NOT NULL
                    CHECK (username = LOWER(username) AND username ~ '^[a-z0-9._]{3,30}$'),
    password_hash   VARCHAR(200) NOT NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    failed_attempts INT          NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    locked_until    TIMESTAMP,
    last_login      TIMESTAMP,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_app_users_username UNIQUE (username),
    CONSTRAINT uq_app_users_staff    UNIQUE (staff_id)      -- one account per employee
);

-- Look at the accounts (password hashes are not shown):
SELECT u.user_id, u.username, s.full_name, s.job_role, u.is_active,
       u.failed_attempts, u.locked_until, u.last_login
FROM app_users u
INNER JOIN staff s ON s.staff_id = u.staff_id
ORDER BY u.user_id;
