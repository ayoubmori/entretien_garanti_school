"""SQLite access layer.

The application is multi-user. Every personal table (profiles, applications,
activity_log) is scoped by user_id. Shared job offers live in a global table.

If a legacy single-user database is detected (a `profile` table but no `users`
table), the database file is backed up and the existing data is attached to a
disabled `legacy@local` account so nothing is silently lost. See
`_migrate_legacy` for details.
"""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager


DB_PATH = Path(__file__).resolve().parent.parent / "data" / "app.sqlite"
VALID_STATUSES = ("a_envoyer", "envoyee", "reponse", "entretien", "refus")
_EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
_PBKDF2_ITERATIONS = 50_000


# ---------------------------------------------------------------------------
# Connection and schema
# ---------------------------------------------------------------------------

@contextmanager
def connect():
    """Yield a SQLite connection, then commit and close it.

    The plain sqlite3.Connection context manager only commits/rolls back;
    it does not close the file handle. On Windows that leaves the database
    file locked, so we close explicitly.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _create_schema(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'free',
            agent_stopped INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            full_name TEXT,
            email TEXT,
            phone TEXT,
            city TEXT,
            skills_json TEXT,
            experiences_json TEXT,
            education_json TEXT,
            languages_json TEXT,
            target_title TEXT,
            target_city TEXT,
            contract_type TEXT,
            cv_text TEXT,
            updated_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT,
            title TEXT,
            company TEXT,
            city TEXT,
            description TEXT,
            date_posted TEXT,
            url TEXT,
            content_hash TEXT UNIQUE
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_id INTEGER NOT NULL,
            score REAL,
            cover_letter TEXT,
            status TEXT NOT NULL DEFAULT 'a_envoyer',
            created_at TEXT,
            updated_at TEXT,
            UNIQUE(user_id, job_id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            details TEXT,
            created_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)


def init_db():
    with connect() as conn:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()}
        is_legacy = ("profile" in tables) and ("users" not in tables)
        if is_legacy:
            _migrate_legacy(conn)
        else:
            _create_schema(conn)


def _migrate_legacy(conn):
    """Upgrade from the single-user schema to the multi-user schema.

    - The database file is backed up next to the original (`.sqlite.backup`).
    - Old profile, applications and activity_log rows are preserved and
      attached to a disabled account `legacy@local` whose password cannot
      be used to log in. The user can log into a new account with their
      own credentials; the legacy rows stay associated with the legacy
      account and can be deleted from the UI.
    - Shared `jobs` rows are kept as-is.
    """
    backup = DB_PATH.with_suffix(".sqlite.backup")
    if not backup.exists():
        backup.write_bytes(DB_PATH.read_bytes())

    old_profile = None
    try:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
        if row:
            old_profile = dict(row)
    except sqlite3.Error:
        pass

    old_apps = []
    try:
        old_apps = [dict(r) for r in conn.execute("SELECT * FROM applications").fetchall()]
    except sqlite3.Error:
        pass

    old_logs = []
    try:
        old_logs = [dict(r) for r in conn.execute("SELECT * FROM activity_log").fetchall()]
    except sqlite3.Error:
        pass

    for t in ("profile", "applications", "activity_log"):
        conn.execute(f"DROP TABLE IF EXISTS {t}")

    _create_schema(conn)

    salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256", secrets.token_bytes(16), salt.encode(), _PBKDF2_ITERATIONS
    ).hex()
    conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, plan, created_at) "
        "VALUES (?,?,?,?,?,?)",
        ("Legacy data (do not log in)", "legacy@local", pw_hash, salt, "free", _now()),
    )
    uid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    if old_profile:
        conn.execute(
            "INSERT INTO profiles (user_id, full_name, email, phone, city, skills_json, "
            "experiences_json, education_json, languages_json, target_title, "
            "target_city, contract_type, cv_text, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (uid,
             old_profile.get("full_name", ""),
             old_profile.get("email", ""),
             old_profile.get("phone", ""),
             old_profile.get("city", ""),
             old_profile.get("skills_json", "[]"),
             old_profile.get("experiences_json", "[]"),
             old_profile.get("education_json", "[]"),
             old_profile.get("languages_json", "[]"),
             old_profile.get("target_title", ""),
             old_profile.get("target_city", ""),
             old_profile.get("contract_type", ""),
             old_profile.get("cv_text", ""),
             _now()),
        )

    for app in old_apps:
        try:
            conn.execute(
                "INSERT INTO applications "
                "(user_id, job_id, score, cover_letter, status, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (uid, app["job_id"], app.get("score"), app.get("cover_letter", ""),
                 app.get("status", "a_envoyer"),
                 app.get("created_at") or _now(), app.get("updated_at") or _now()),
            )
        except sqlite3.Error:
            continue

    for lg in old_logs:
        conn.execute(
            "INSERT INTO activity_log (user_id, action, details, created_at) "
            "VALUES (?,?,?,?)",
            (uid, lg.get("action", ""), lg.get("details", ""),
             lg.get("created_at") or _now()),
        )

    conn.execute(
        "INSERT INTO activity_log (user_id, action, details, created_at) "
        "VALUES (?,?,?,?)",
        (uid, "MIGRATION",
         "Legacy single-user data preserved under account legacy@local",
         _now()),
    )


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def create_user(name, email, password, plan="free"):
    """Create a new user. Raises ValueError on invalid input or duplicate email."""
    email = (email or "").strip().lower()
    name = (name or "").strip()
    if not name:
        raise ValueError("Le nom est obligatoire.")
    if not _EMAIL_RE.match(email):
        raise ValueError("Format d'email invalide.")
    if not password or len(password) < 6:
        raise ValueError("Le mot de passe doit contenir au moins 6 caractères.")

    salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), _PBKDF2_ITERATIONS
    ).hex()

    with connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, password_salt, plan, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (name, email, pw_hash, salt, plan, _now()),
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("Cet email est déjà utilisé.")


def verify_user(email, password):
    """Return the user dict if credentials are valid, else None."""
    email = (email or "").strip().lower()
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
    if not row:
        return None
    expected = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), row["password_salt"].encode(), _PBKDF2_ITERATIONS
    ).hex()
    if hmac.compare_digest(expected, row["password_hash"]):
        return dict(row)
    return None


def get_user(user_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def update_user_plan(user_id, plan):
    if plan not in ("free", "pro", "premium"):
        raise ValueError(f"Plan inconnu : {plan}")
    with connect() as conn:
        conn.execute("UPDATE users SET plan = ? WHERE id = ?", (plan, user_id))
    log_activity(user_id, "PLAN", f"Plan changé → {plan}")


def delete_user(user_id):
    """Delete the user and every personal record. Shared `jobs` are preserved."""
    with connect() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    # profiles, applications, activity_log cascade via foreign keys.
    # Any orphan logs created before login are not tied to a user.


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------

def save_profile(user_id, p):
    with connect() as conn:
        conn.execute(
            "INSERT INTO profiles "
            "(user_id, full_name, email, phone, city, skills_json, experiences_json, "
            "education_json, languages_json, target_title, target_city, contract_type, "
            "cv_text, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET "
            "full_name = excluded.full_name, "
            "email = excluded.email, "
            "phone = excluded.phone, "
            "city = excluded.city, "
            "skills_json = excluded.skills_json, "
            "experiences_json = excluded.experiences_json, "
            "education_json = excluded.education_json, "
            "languages_json = excluded.languages_json, "
            "target_title = excluded.target_title, "
            "target_city = excluded.target_city, "
            "contract_type = excluded.contract_type, "
            "cv_text = excluded.cv_text, "
            "updated_at = excluded.updated_at",
            (user_id, p.get("full_name", ""), p.get("email", ""), p.get("phone", ""),
             p.get("city", ""), json.dumps(p.get("skills", [])),
             json.dumps(p.get("experiences", [])),
             json.dumps(p.get("education", [])),
             json.dumps(p.get("languages", [])),
             p.get("target_title", ""), p.get("target_city", ""),
             p.get("contract_type", ""), p.get("cv_text", ""), _now()),
        )
    log_activity(user_id, "CV_IMPORTE", f"{len(p.get('skills', []))} compétences")


def get_profile(user_id):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?", (user_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("skills", "experiences", "education", "languages"):
        d[k] = json.loads(d.pop(f"{k}_json") or "[]")
    return d


# ---------------------------------------------------------------------------
# Jobs (shared across users)
# ---------------------------------------------------------------------------

def save_jobs(jobs):
    added = 0
    with connect() as conn:
        for j in jobs:
            h = hashlib.sha256(
                f"{j.get('title', '')}|{j.get('company', '')}|{j.get('city', '')}"
                .lower().encode()
            ).hexdigest()[:16]
            cur = conn.execute(
                "INSERT OR IGNORE INTO jobs "
                "(source, title, company, city, description, date_posted, url, content_hash) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (j.get("source", "api"), j.get("title", ""), j.get("company", ""),
                 j.get("city", ""), j.get("description", ""),
                 j.get("date_posted", ""), j.get("url", ""), h),
            )
            added += cur.rowcount
    return added


def get_all_jobs():
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM jobs ORDER BY id DESC"
        ).fetchall()]


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

def create_application(user_id, job_id, score, cover_letter, status="a_envoyer"):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO applications "
            "(user_id, job_id, score, cover_letter, status, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, job_id, score, cover_letter, status, _now(), _now()),
        )
        return cur.lastrowid


def update_application_status(user_id, app_id, status):
    if status not in VALID_STATUSES:
        raise ValueError(f"Statut invalide : {status}")
    with connect() as conn:
        cur = conn.execute(
            "UPDATE applications SET status = ?, updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            (status, _now(), app_id, user_id),
        )
        if cur.rowcount == 0:
            raise ValueError("Candidature introuvable ou accès refusé.")
        if status == "entretien":
            conn.execute(
                "UPDATE users SET agent_stopped = 1 WHERE id = ?", (user_id,)
            )
    log_activity(user_id, "STATUT", f"Candidature #{app_id} → {status}")


def get_applications(user_id):
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT a.*, j.title, j.company, j.city, j.source, j.url "
            "FROM applications a JOIN jobs j ON j.id = a.job_id "
            "WHERE a.user_id = ? ORDER BY a.updated_at DESC",
            (user_id,),
        ).fetchall()]


def count_applications(user_id):
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ?", (user_id,)
        ).fetchone()[0]


def has_obtained_interview(user_id):
    """True once the user has registered at least one interview.

    The flag is persistent — changing the application's status back to
    another value does not re-enable the agent. Use `reset_agent()` to
    clear it (only exposed for demonstration).
    """
    with connect() as conn:
        row = conn.execute(
            "SELECT agent_stopped FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return bool(row and row["agent_stopped"])


def reset_agent(user_id):
    """Demo helper: clear the stopping-rule flag for this user."""
    with connect() as conn:
        conn.execute(
            "UPDATE users SET agent_stopped = 0 WHERE id = ?", (user_id,)
        )
    log_activity(user_id, "RESET_AGENT", "Règle d'arrêt réinitialisée (démo)")


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------

def log_activity(user_id, action, details=""):
    with connect() as conn:
        conn.execute(
            "INSERT INTO activity_log (user_id, action, details, created_at) "
            "VALUES (?,?,?,?)",
            (user_id, action, details, _now()),
        )


def get_activity_log(user_id, limit=50):
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM activity_log WHERE user_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()]