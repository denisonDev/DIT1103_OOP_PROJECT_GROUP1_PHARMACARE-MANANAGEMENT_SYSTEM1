"""Login system: password hashing, accounts and authentication.

Security choices (Digital Public Goods: privacy & security by design)
  * Passwords are never stored - only a salted PBKDF2-HMAC-SHA256 hash (200 000 rounds).
  * The same error message is shown for "unknown user" and "wrong password".
  * 5 wrong passwords lock the account for 15 minutes (brute-force protection).
  * All SQL uses %s parameters (no SQL injection).
The permissions of a logged-in user come from the polymorphic Staff.permissions().
"""
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from .exceptions import AuthenticationError, DatabaseError, ValidationError
from .models import Staff

ITERATIONS = 200_000
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
USERNAME_RULE = re.compile(r"[a-z0-9._]{3,30}")
_ALGORITHM = "pbkdf2_sha256"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS app_users (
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
    CONSTRAINT uq_app_users_staff    UNIQUE (staff_id))
"""


# ---------------------------------------------------------------------------
# password helpers (static, no database needed)
# ---------------------------------------------------------------------------
def hash_password(password, salt=None, iterations=ITERATIONS):
    """Return 'pbkdf2_sha256$iterations$salt$hash' (salt and hash in hexadecimal)."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"{_ALGORITHM}${iterations}${salt}${digest.hex()}"


def verify_password(password, stored):
    """True when the password matches the stored hash (constant-time comparison)."""
    try:
        algorithm, iterations, salt, _ = stored.split("$")
        if algorithm != _ALGORITHM:
            return False
        candidate = hash_password(password, salt, int(iterations))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(candidate, stored)


def check_username(username):
    """Validate and normalise a username (lower case, 3-30 letters, digits, dot, underscore)."""
    name = (username or "").strip().lower()
    if not USERNAME_RULE.fullmatch(name):
        raise ValidationError("Username must be 3-30 characters: letters, digits, '.' or '_'.")
    return name


def check_password_strength(password):
    if len(password or "") < 8:
        raise ValidationError("Password must have at least 8 characters.")
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise ValidationError("Password must contain at least one letter and one digit.")


# ---------------------------------------------------------------------------
# the logged-in user
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class UserAccount:
    """An application account together with the staff member it belongs to."""
    user_id: int
    username: str
    staff: Staff                       # Staff, Pharmacist or Manager (polymorphism)
    is_active: bool = True
    last_login: object = None
    is_locked: bool = False

    @property
    def staff_id(self):
        return self.staff.pk

    @property
    def role(self):
        return self.staff.job_role

    @property
    def full_name(self):
        return self.staff.full_name

    def can(self, permission):
        return permission in self.staff.permissions()

    @property
    def is_manager(self):
        return self.can("view_reports")

    @classmethod
    def from_row(cls, row):
        staff = Staff.from_row({"staff_id": row["staff_id"], "full_name": row["full_name"],
                                "phone": row["phone"], "hire_date": row["hire_date"],
                                "job_role": row["job_role"]})
        return cls(row["user_id"], row["username"], staff, row["is_active"],
                   row.get("last_login"), bool(row.get("is_locked", False)))


# ---------------------------------------------------------------------------
# the service used by the GUI
# ---------------------------------------------------------------------------
class AuthService:
    _SELECT = ("SELECT u.user_id, u.username, u.password_hash, u.is_active, u.last_login, "
               "       (u.locked_until IS NOT NULL AND u.locked_until > CURRENT_TIMESTAMP) AS is_locked, "
               "       s.staff_id, s.full_name, s.phone, s.hire_date, s.job_role "
               "FROM app_users u JOIN staff s ON s.staff_id = u.staff_id ")

    def __init__(self, db):
        self.db = db

    def ensure_table(self):
        self.db.execute(CREATE_TABLE_SQL)

    def has_users(self):
        row = self.db.execute("SELECT COUNT(*) AS n FROM app_users", fetch="one")
        return bool(row and row["n"])

    # ---- login -----------------------------------------------------------------
    def authenticate(self, username, password):
        """Return the UserAccount or raise AuthenticationError."""
        generic = AuthenticationError("Invalid username or password.")
        name = (username or "").strip().lower()
        if not name or not password:
            raise AuthenticationError("Enter your username and password.")
        row = self.db.execute(self._SELECT + "WHERE u.username = %s", (name,), fetch="one")
        if row is None:
            hash_password(password)                 # same work as a real check (timing)
            raise generic
        if row["is_locked"]:
            raise AuthenticationError(
                f"This account is locked for {LOCK_MINUTES} minutes after too many wrong passwords.")
        if not verify_password(password, row["password_hash"]):
            self.db.execute(
                "UPDATE app_users SET "
                " failed_attempts = CASE WHEN failed_attempts + 1 >= %s THEN 0 ELSE failed_attempts + 1 END, "
                " locked_until = CASE WHEN failed_attempts + 1 >= %s "
                "                     THEN CURRENT_TIMESTAMP + (%s || ' minutes')::INTERVAL END "
                "WHERE user_id = %s",
                (MAX_FAILED_ATTEMPTS, MAX_FAILED_ATTEMPTS, str(LOCK_MINUTES), row["user_id"]))
            raise generic
        if not row["is_active"]:
            raise AuthenticationError("This account is disabled. Ask a manager to enable it.")
        self.db.execute("UPDATE app_users SET failed_attempts = 0, locked_until = NULL, "
                        "last_login = CURRENT_TIMESTAMP WHERE user_id = %s", (row["user_id"],))
        return UserAccount.from_row(row)

    # ---- account management ------------------------------------------------------
    def create_user(self, staff_id, username, password):
        name = check_username(username)
        check_password_strength(password)
        try:
            self.db.execute("INSERT INTO app_users (staff_id, username, password_hash) "
                            "VALUES (%s, %s, %s)", (staff_id, name, hash_password(password)))
        except DatabaseError as exc:
            text = str(exc).lower()
            if "uq_app_users_username" in text:
                raise ValidationError("That username is already taken.") from exc
            if "uq_app_users_staff" in text:
                raise ValidationError("This staff member already has an account.") from exc
            raise

    def change_password(self, user_id, old_password, new_password):
        row = self.db.execute("SELECT password_hash FROM app_users WHERE user_id = %s",
                              (user_id,), fetch="one")
        if row is None or not verify_password(old_password, row["password_hash"]):
            raise AuthenticationError("The current password is not correct.")
        self.reset_password(user_id, new_password)

    def reset_password(self, user_id, new_password):
        check_password_strength(new_password)
        self.db.execute("UPDATE app_users SET password_hash = %s, failed_attempts = 0, "
                        "locked_until = NULL WHERE user_id = %s",
                        (hash_password(new_password), user_id))

    def set_active(self, user_id, active):
        self.db.execute("UPDATE app_users SET is_active = %s WHERE user_id = %s", (active, user_id))

    def list_users(self):
        rows = self.db.execute(self._SELECT + "ORDER BY u.user_id", fetch="all")
        return [UserAccount.from_row(r) for r in rows]

    def staff_without_account(self):
        """Staff members that can still receive an account (managers first)."""
        rows = self.db.execute(
            "SELECT s.staff_id, s.full_name, s.phone, s.hire_date, s.job_role FROM staff s "
            "WHERE NOT EXISTS (SELECT 1 FROM app_users u WHERE u.staff_id = s.staff_id) "
            "ORDER BY (s.job_role = 'Manager') DESC, s.full_name", fetch="all")
        return [Staff.from_row(r) for r in rows]
