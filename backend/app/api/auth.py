"""
X-Guardian — Authentication API
User signup, login, and JWT token management
"""
import hashlib
import hmac
import base64
import json
import time
import sqlite3
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from typing import Optional
from ..core.database import get_conn

router = APIRouter()
security_scheme = HTTPBearer(auto_error=False)

# ── SECRET KEY ────────────────────────────────────────────────
SECRET_KEY = "X-GUARDIAN-SECRET-2026"
TOKEN_EXPIRE_HOURS = 24

# ── PYDANTIC MODELS ───────────────────────────────────────────
class SignupRequest(BaseModel):
    username: str
    email: str
    password: str
    full_name: Optional[str] = ""

class LoginRequest(BaseModel):
    username: str
    password: str

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    created_at: str

# ── PASSWORD HASHING ──────────────────────────────────────────
def hash_password(password: str) -> str:
    return hashlib.sha256((password + SECRET_KEY).encode()).hexdigest()

def verify_password(password: str, hashed: str) -> bool:
    return hash_password(password) == hashed

# ── SIMPLE JWT (no external dep) ─────────────────────────────
def create_token(payload: dict) -> str:
    payload["exp"] = int(time.time()) + TOKEN_EXPIRE_HOURS * 3600
    header  = base64.urlsafe_b64encode(json.dumps({"alg":"HS256","typ":"JWT"}).encode()).decode().rstrip("=")
    body    = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig_raw = hmac.new(SECRET_KEY.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()
    sig     = base64.urlsafe_b64encode(sig_raw).decode().rstrip("=")
    return f"{header}.{body}.{sig}"

def decode_token(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        body = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(body))
        if payload.get("exp", 0) < time.time():
            return None
        header  = parts[0]
        sig_raw = hmac.new(SECRET_KEY.encode(), f"{header}.{parts[1]}".encode(), hashlib.sha256).digest()
        expected = base64.urlsafe_b64encode(sig_raw).decode().rstrip("=")
        if not hmac.compare_digest(expected, parts[2]):
            return None
        return payload
    except Exception:
        return None

# ── DB HELPERS ────────────────────────────────────────────────
def init_users_table():
    with get_conn() as conn:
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
        # Auto-create default admin
        conn.execute("""
            INSERT OR IGNORE INTO users (username, email, password, full_name, role)
            VALUES ('admin', 'admin@xguardian.local', ?, 'System Admin', 'admin')
        """, (hash_password("admin123"),))

def get_user_by_username(username: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username=? AND is_active=1", (username,)
        ).fetchone()
        return dict(row) if row else None

def get_user_by_id(user_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id=? AND is_active=1", (user_id,)
        ).fetchone()
        return dict(row) if row else None

def create_user(username: str, email: str, password: str, full_name: str, role: str = "user"):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users (username, email, password, full_name, role) VALUES (?,?,?,?,?)",
            (username, email, hash_password(password), full_name, role)
        )

def get_all_users():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, email, full_name, role, is_active, last_login, created_at FROM users ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

def update_last_login(user_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE users SET last_login=CURRENT_TIMESTAMP WHERE id=?", (user_id,))

def delete_user(user_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE users SET is_active=0 WHERE id=?", (user_id,))

def update_user_role(user_id: int, role: str):
    with get_conn() as conn:
        conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))

# ── AUTH DEPENDENCY ───────────────────────────────────────────
def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security_scheme)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = get_user_by_id(payload["user_id"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

def require_admin(user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

# ── ROUTES ────────────────────────────────────────────────────
@router.post("/signup")
async def signup(req: SignupRequest):
    init_users_table()
    if get_user_by_username(req.username):
        raise HTTPException(status_code=400, detail="Username already taken")
    try:
        create_user(req.username, req.email, req.password, req.full_name or "")
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(status_code=400, detail="Email already registered")
        raise HTTPException(status_code=500, detail="Registration failed")
    user = get_user_by_username(req.username)
    token = create_token({"user_id": user["id"], "role": user["role"], "username": user["username"]})
    return {"token": token, "role": user["role"], "username": user["username"], "message": "Account created"}

@router.post("/login")
async def login(req: LoginRequest):
    init_users_table()
    user = get_user_by_username(req.username)
    if not user or not verify_password(req.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    update_last_login(user["id"])
    token = create_token({"user_id": user["id"], "role": user["role"], "username": user["username"]})
    return {"token": token, "role": user["role"], "username": user["username"], "message": "Login successful"}

@router.get("/me")
async def get_me(current_user=Depends(get_current_user)):
    return {k: v for k, v in current_user.items() if k != "password"}

@router.get("/users", dependencies=[Depends(require_admin)])
async def list_users():
    return get_all_users()

@router.delete("/users/{user_id}", dependencies=[Depends(require_admin)])
async def remove_user(user_id: int):
    delete_user(user_id)
    return {"status": "deleted"}

@router.patch("/users/{user_id}/role", dependencies=[Depends(require_admin)])
async def change_role(user_id: int, role: str):
    if role not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="Invalid role")
    update_user_role(user_id, role)
    return {"status": "updated"}
