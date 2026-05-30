"""
X-Guardian Database Layer
SQLite3 — Full CRUD for all 7 tables
"""
import sqlite3
import os
from contextlib import contextmanager

# ── PATHS ────────────────────────────────────────────────────────────
DB_PATH   = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "logs", "x_guardian.db"))
FACES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "faces"))
SCHEMA    = os.path.join(os.path.dirname(__file__), "schema.sql")


@contextmanager
def get_conn():
    """Context manager — auto-commit and auto-close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── INIT ─────────────────────────────────────────────────────────────
def _migrate(conn):
    """Auto-migration: safely adds missing columns to existing tables."""
    migrations = [
        ("registry",  "is_active",     "INTEGER NOT NULL DEFAULT 1"),
        ("registry",  "age",           "INTEGER"),
        ("registry",  "description",   "TEXT"),
        ("incidents", "snapshot_path", "TEXT"),
        ("incidents", "is_night_mode", "INTEGER DEFAULT 0"),
        ("incidents", "is_resolved",   "INTEGER DEFAULT 0"),
        ("incidents", "resolved_at",   "TIMESTAMP"),
    ]
    for table, column, col_def in migrations:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
            print(f"[DB] Migration: added {table}.{column}")
        except Exception:
            pass  # Already exists — skip


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(FACES_DIR, exist_ok=True)

    with open(SCHEMA, "r") as f:
        schema_sql = f.read()

    with get_conn() as conn:
        conn.executescript(schema_sql)
        _migrate(conn)

    print(f"[DB] Ready at {DB_PATH}")


# ══════════════════════════════════════════════════════════════════════
# TABLE 1 — REGISTRY (Face Recognition)
# ══════════════════════════════════════════════════════════════════════
def add_person(name: str, status: str, threat_level: float, photo_path: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO registry (name, status, threat_level, photo_path) VALUES (?,?,?,?)",
            (name, status.upper(), threat_level, photo_path)
        )
        return cur.lastrowid


def get_all_persons():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, status, threat_level, photo_path, added_on FROM registry WHERE is_active=1 ORDER BY added_on DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_person_by_name(name: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name, status, threat_level FROM registry WHERE name=? AND is_active=1", (name,)
        ).fetchone()
        return dict(row) if row else None


def get_face_registry():
    """Returns (name, status, photo_path) tuples for face engine training."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name, status, photo_path FROM registry WHERE photo_path IS NOT NULL AND is_active=1"
        ).fetchall()
        return [(r["name"], r["status"], r["photo_path"]) for r in rows]


def update_last_seen(name: str):
    with get_conn() as conn:
        conn.execute("UPDATE registry SET last_seen=CURRENT_TIMESTAMP WHERE name=?", (name,))


def delete_person(person_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT photo_path FROM registry WHERE id=?", (person_id,)).fetchone()
        if row and row["photo_path"] and os.path.exists(row["photo_path"]):
            os.remove(row["photo_path"])
        conn.execute("UPDATE registry SET is_active=0 WHERE id=?", (person_id,))


# ══════════════════════════════════════════════════════════════════════
# TABLE 2 — INCIDENTS
# ══════════════════════════════════════════════════════════════════════
def log_incident(event_type: str, severity: str, details: str, label: str = None,
                 confidence: float = None, person_id: int = None,
                 camera_source: str = "0", is_night_mode: bool = False,
                 snapshot_path: str = None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO incidents
               (event_type, severity, details, label, confidence,
                person_id, camera_source, is_night_mode, snapshot_path)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (event_type, severity.upper(), details, label, confidence,
             person_id, camera_source, int(is_night_mode), snapshot_path)
        )
        return cur.lastrowid


def get_incidents(limit: int = 100, severity: str = None):
    with get_conn() as conn:
        if severity:
            rows = conn.execute(
                "SELECT * FROM v_recent_alerts WHERE severity=? LIMIT ?", (severity, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM v_recent_alerts LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


def get_today_summary():
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM v_today_summary").fetchone()
        return dict(row) if row else {}


def resolve_incident(incident_id: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE incidents SET is_resolved=1, resolved_at=CURRENT_TIMESTAMP WHERE id=?",
            (incident_id,)
        )


# ══════════════════════════════════════════════════════════════════════
# TABLE 3 — DETECTIONS LOG
# ══════════════════════════════════════════════════════════════════════
def log_detection(label: str, confidence: float, box: list,
                  camera_source: str = "0", person_id: int = None,
                  incident_id: int = None):
    x1, y1, x2, y2 = box if len(box) == 4 else (0, 0, 0, 0)
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO detections
               (label, confidence, box_x1, box_y1, box_x2, box_y2,
                camera_source, person_id, incident_id)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (label, confidence, x1, y1, x2, y2, camera_source, person_id, incident_id)
        )


def get_top_detections():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM v_top_detections LIMIT 20").fetchall()
        return [dict(r) for r in rows]


def cleanup_old_detections(days: int = 30):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM detections WHERE detected_at < datetime('now', ?)",
            (f"-{days} days",)
        )


# ══════════════════════════════════════════════════════════════════════
# TABLE 4 — CAMERA SESSIONS
# ══════════════════════════════════════════════════════════════════════
def start_camera_session(source: str) -> int:
    src = str(source)
    if src.isdigit():
        stype = "WEBCAM" if src == "0" else "USB"
    elif src.startswith("rtsp"):
        stype = "RTSP"
    elif "4747" in src or "8080" in src:
        stype = "MOBILE"
    else:
        stype = "HTTP"

    with get_conn() as conn:
        # End any previously active session
        conn.execute("UPDATE camera_sessions SET status='ENDED', ended_at=CURRENT_TIMESTAMP WHERE status='ACTIVE'")
        cur = conn.execute(
            "INSERT INTO camera_sessions (source, source_type) VALUES (?,?)", (src, stype)
        )
        return cur.lastrowid


def end_camera_session(session_id: int, total_frames: int = 0,
                       total_incidents: int = 0, avg_latency: float = 0.0):
    with get_conn() as conn:
        conn.execute(
            """UPDATE camera_sessions
               SET status='ENDED', ended_at=CURRENT_TIMESTAMP,
                   total_frames=?, total_incidents=?, avg_latency_ms=?
               WHERE id=?""",
            (total_frames, total_incidents, avg_latency, session_id)
        )


def get_camera_sessions(limit: int = 20):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM camera_sessions ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
# TABLE 5 — SYSTEM CONFIG
# ══════════════════════════════════════════════════════════════════════
def get_config(key: str, default=None):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def set_config(key: str, value: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO system_config(key, value, updated_at) VALUES(?,?,CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
            (key, str(value))
        )


def get_all_config():
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value, description, updated_at FROM system_config").fetchall()
        return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
# TABLE 6 — ACCESS LOG
# ══════════════════════════════════════════════════════════════════════
def log_access(ip: str, key_used: str, authorized: bool, user_agent: str = ""):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO access_log(ip_address, access_key_used, is_authorized, user_agent) VALUES(?,?,?,?)",
            (ip, key_used, int(authorized), user_agent)
        )


def get_access_log(limit: int = 50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM access_log ORDER BY accessed_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
# TABLE 7 — ALERTS SENT
# ══════════════════════════════════════════════════════════════════════
def log_alert_sent(incident_id: int, channel: str, recipient: str,
                   delivered: bool, error: str = None):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO alerts_sent(incident_id, channel, recipient, is_delivered, error_message) VALUES(?,?,?,?,?)",
            (incident_id, channel.upper(), recipient, int(delivered), error)
        )


def get_alerts_sent(limit: int = 50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM alerts_sent ORDER BY sent_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
# DASHBOARD STATS — single call for all counts
# ══════════════════════════════════════════════════════════════════════
def get_dashboard_stats():
    with get_conn() as conn:
        total_persons  = conn.execute("SELECT COUNT(*) FROM registry WHERE is_active=1").fetchone()[0]
        known_persons  = conn.execute("SELECT COUNT(*) FROM registry WHERE status='KNOWN' AND is_active=1").fetchone()[0]
        criminals      = conn.execute("SELECT COUNT(*) FROM registry WHERE status='CRIMINAL' AND is_active=1").fetchone()[0]
        total_incidents= conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        today_incidents= conn.execute("SELECT COUNT(*) FROM incidents WHERE DATE(created_at)=DATE('now')").fetchone()[0]
        high_alerts    = conn.execute("SELECT COUNT(*) FROM incidents WHERE severity IN ('HIGH','CRITICAL')").fetchone()[0]
        top_label      = conn.execute("SELECT label FROM v_top_detections LIMIT 1").fetchone()

        return {
            "total_persons":   total_persons,
            "known_persons":   known_persons,
            "criminals":       criminals,
            "total_incidents": total_incidents,
            "today_incidents": today_incidents,
            "high_alerts":     high_alerts,
            "top_detected":    top_label[0] if top_label else "—",
        }
