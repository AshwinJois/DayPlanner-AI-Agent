# postgres.py

import os
from contextlib import contextmanager
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
print("DATABASE_URL:", DATABASE_URL)

# ── Connection ────────────────────────────────────────────────────────────────

@contextmanager
def get_conn():
    """Yields a psycopg2 connection and commits/rolls back automatically."""
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

# ── Schema additions (add to init_db) ────────────────────────────────────────

def init_db():
    """Creates tables if they don't exist. Safe to call on every app start."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    name          TEXT NOT NULL,
                    city          TEXT,
                    timezone      TEXT DEFAULT 'UTC',
                    activity_prefs TEXT[] DEFAULT '{}',
                    work_start    TIME DEFAULT '09:00',
                    work_end      TIME DEFAULT '18:00',
                    notes         TEXT,
                    created_at    TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS saved_plans (
                    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    input_request  TEXT NOT NULL,
                    final_plan     TEXT NOT NULL,
                    created_at     TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS learned_preferences (
                    user_id         UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    summary         TEXT NOT NULL DEFAULT '',
                    raw_observations JSONB NOT NULL DEFAULT '[]',
                    updated_at      TIMESTAMPTZ DEFAULT NOW()
                );
            """)

# ── saved_plans CRUD ──────────────────────────────────────────────────────────

def save_plan(user_id: str, input_request: str, final_plan: str) -> dict:
    """Saves a completed, user-approved plan."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO saved_plans (user_id, input_request, final_plan)
                VALUES (%s, %s, %s)
                RETURNING *
                """,
                (user_id, input_request, final_plan),
            )
            return dict(cur.fetchone())

# ── get plans for the user ──────────────────────────────────────────────────────────

def get_plans_for_user(user_id: str, limit: int = 20) -> list[dict]:
    """Returns the most recent saved plans for a user."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT * FROM saved_plans
                WHERE user_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_id, limit),
            )
            return [dict(r) for r in cur.fetchall()]


# ── learned_preferences CRUD ──────────────────────────────────────────────────

def get_learned_preferences(user_id: str) -> dict | None:
    """Returns the learned_preferences row for a user, or None."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM learned_preferences WHERE user_id = %s",
                (user_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None


def upsert_learned_preferences(
    user_id: str,
    new_summary: str,
    new_observation: dict,  # e.g. {"plan_id": "...", "tags": [...], "note": "..."}
) -> dict:
    """
    Appends a new observation to raw_observations and overwrites the summary.
    Uses INSERT ... ON CONFLICT to handle the upsert cleanly.
    """
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO learned_preferences (user_id, summary, raw_observations, updated_at)
                VALUES (%s, %s, %s::jsonb, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    summary          = EXCLUDED.summary,
                    raw_observations = learned_preferences.raw_observations || EXCLUDED.raw_observations,
                    updated_at       = NOW()
                RETURNING *
                """,
                (
                    user_id,
                    new_summary,
                    psycopg2.extras.Json([new_observation]),
                ),
            )
            return dict(cur.fetchone())


# ── CRUD ──────────────────────────────────────────────────────────────────────

def create_user(
    name: str,
    city: str,
    timezone: str,
    activity_prefs: list[str],
    work_start: str,
    work_end: str,
    notes: str = "",
) -> dict:
    """Inserts a new user and returns the full row as a dict."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO users (name, city, timezone, activity_prefs, work_start, work_end, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (name, city, timezone, activity_prefs, work_start, work_end, notes),
            )
            return dict(cur.fetchone())


def get_all_users() -> list[dict]:
    """Returns all users ordered by name."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM users ORDER BY name ASC")
            return [dict(r) for r in cur.fetchall()]


def get_user(user_id: str) -> dict | None:
    """Returns a single user by UUID, or None if not found."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            row = cur.fetchone()
            return dict(row) if row else None


def update_user(user_id: str, **fields) -> dict:
    """
    Partial update — only pass the fields you want to change.
    e.g. update_user(uid, city="Berlin", work_start="08:00")
    """
    allowed = {"name", "city", "timezone", "activity_prefs", "work_start", "work_end", "notes"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_user(user_id)

    set_clause = ", ".join(f"{k} = %s" for k in updates)
    values = list(updates.values()) + [user_id]

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"UPDATE users SET {set_clause} WHERE id = %s RETURNING *",
                values,
            )
            return dict(cur.fetchone())


def delete_user(user_id: str) -> bool:
    """Deletes a user. Returns True if a row was deleted."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            return cur.rowcount > 0


# ── Memory string for LLM ─────────────────────────────────────────────────────

def user_memory_prompt(user: dict) -> str:
    """
    Converts a user profile dict into a compact natural-language block
    that can be injected directly into an LLM prompt.
    """
    prefs = ", ".join(user.get("activity_prefs") or []) or "no specific preferences"
    work_start = str(user.get("work_start", "09:00"))[:5]
    work_end   = str(user.get("work_end",   "18:00"))[:5]
    notes      = user.get("notes", "").strip()

    lines = [
        f"User: {user['name']}",
        f"City: {user.get('city', 'unknown')}",
        f"Timezone: {user.get('timezone', 'UTC')}",
        f"Activity preferences: {prefs}",
        f"Typical working hours: {work_start}–{work_end}",
    ]
    if notes:
        lines.append(f"Additional notes: {notes}")

    return "\n".join(lines)