"""
X-Guardian — Standalone Database Initialiser
=============================================
Run this script ONCE before starting the server (or any time the
database is missing / corrupted) to create a fresh x_guardian.db.

Usage (from the backend/ directory):
    python init_db.py

Or from any directory by passing the backend path:
    python init_db.py --backend /full/path/to/backend
"""

import os
import sys
import sqlite3
import hashlib
import argparse

# ── Resolve the backend directory ────────────────────────────────────
parser = argparse.ArgumentParser(description="X-Guardian DB Initialiser")
parser.add_argument(
    "--backend",
    default=None,
    help="Path to the backend/ folder (default: directory where this script lives)"
)
args = parser.parse_args()

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR  = args.backend if args.backend else SCRIPT_DIR

DB_DIR       = os.path.join(BACKEND_DIR, "logs")
DB_PATH      = os.path.join(DB_DIR, "x_guardian.db")
SCHEMA_PATH  = os.path.join(BACKEND_DIR, "app", "core", "schema.sql")
FACES_DIR    = os.path.join(BACKEND_DIR, "data", "faces")

SECRET_KEY   = "X-GUARDIAN-SECRET-2026"   # must match auth.py


def hash_password(password: str) -> str:
    return hashlib.sha256((password + SECRET_KEY).encode()).hexdigest()


def main():
    print("=" * 55)
    print("  X-Guardian — Database Initialiser")
    print("=" * 55)

    # ── Verify schema exists ─────────────────────────────────────────
    if not os.path.exists(SCHEMA_PATH):
        print(f"\n[ERROR] schema.sql not found at:\n  {SCHEMA_PATH}")
        print("\nMake sure you are running this script from the backend/ folder,")
        print("or pass --backend /path/to/backend as an argument.")
        sys.exit(1)

    # ── Create required directories ──────────────────────────────────
    os.makedirs(DB_DIR,    exist_ok=True)
    os.makedirs(FACES_DIR, exist_ok=True)
    print(f"\n[OK] Directories ready.")
    print(f"     DB   → {DB_PATH}")
    print(f"     Faces→ {FACES_DIR}")

    # ── Warn if a DB already exists ──────────────────────────────────
    if os.path.exists(DB_PATH):
        size_kb = os.path.getsize(DB_PATH) // 1024
        print(f"\n[WARN] Database already exists ({size_kb} KB).")
        answer = input("       Overwrite and start fresh? (yes/no): ").strip().lower()
        if answer not in ("yes", "y"):
            print("[SKIP] Database left unchanged. Exiting.")
            sys.exit(0)
        os.remove(DB_PATH)
        print("[OK]  Old database removed.")

    # ── Load and run schema ──────────────────────────────────────────
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(schema_sql)

    # ── Auto-migration (same as database.py) ─────────────────────────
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
        except Exception:
            pass  # Column already exists

    # ── Create users table (from auth.py) ────────────────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT NOT NULL UNIQUE,
            email       TEXT NOT NULL UNIQUE,
            password    TEXT NOT NULL,
            full_name   TEXT DEFAULT '',
            role        TEXT NOT NULL DEFAULT 'user'
                        CHECK(role IN ('admin','user')),
            is_active   INTEGER NOT NULL DEFAULT 1,
            last_login  TIMESTAMP,
            created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── Insert default admin account ─────────────────────────────────
    conn.execute("""
        INSERT OR IGNORE INTO users (username, email, password, full_name, role)
        VALUES ('admin', 'admin@xguardian.local', ?, 'System Admin', 'admin')
    """, (hash_password("admin123"),))

    conn.commit()
    conn.close()

    # ── Final report ─────────────────────────────────────────────────
    size_kb = os.path.getsize(DB_PATH) // 1024
    print(f"\n[OK]  Database created successfully ({size_kb} KB).")
    print(f"\n  Tables created:")
    print(f"    registry · incidents · detections · camera_sessions")
    print(f"    system_config · access_log · alerts_sent · users")
    print(f"\n  Default admin account:")
    print(f"    Username : admin")
    print(f"    Password : admin123")
    print(f"\n  ⚠  Change the admin password after first login!\n")
    print("=" * 55)
    print("  You can now start the server:  python run.py")
    print("=" * 55)


if __name__ == "__main__":
    main()
