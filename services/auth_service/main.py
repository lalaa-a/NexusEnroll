from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import sqlite3, os, hashlib, hmac, time, json
from passlib.context import CryptContext
import jwt
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import requests

TIMEZONE = ZoneInfo("Asia/Colombo")
SECRET_KEY = os.environ.get("NE_AUTH_SECRET", "supersecret_nexusenroll_key")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 12

STUDENT_SERVICE_URL = os.environ.get("NE_STUDENT_URL", "http://127.0.0.1:8004")
DEPT_SERVICE_URL = os.environ.get("NE_DEPT_URL", "http://127.0.0.1:8002")

DB_PATH = os.environ.get("NE_AUTH_DB", "auth.db")
os.makedirs(os.path.dirname(DB_PATH) if os.path.dirname(DB_PATH) else ".", exist_ok=True)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password_hash TEXT,
        role TEXT CHECK(role IN ('student','instructor','admin')),
        department_id INTEGER,
        enabled INTEGER DEFAULT 1,
        created_at TEXT
    )""")
    conn.commit()

    # Seed default admin and one instructor for first run
    cur.execute("SELECT COUNT(*) as c FROM users WHERE role='admin'")
    if cur.fetchone()["c"] == 0:
        cur.execute("INSERT INTO users(name,email,password_hash,role,department_id,created_at) VALUES(?,?,?,?,?,?)",
            ("Admin", "admin@nexus.edu", pwd_context.hash("admin123"), "admin", None, datetime.now(TIMEZONE).isoformat()))
    cur.execute("SELECT COUNT(*) as c FROM users WHERE role='instructor'")
    if cur.fetchone()["c"] == 0:
        cur.execute("INSERT INTO users(name,email,password_hash,role,department_id,created_at) VALUES(?,?,?,?,?,?)",
            ("Mr. Tharindu", "tharindu@nexus.edu", pwd_context.hash("instruct123"), "instructor", None, datetime.now(TIMEZONE).isoformat()))
    conn.commit()
    conn.close()

init_db()

app = FastAPI(title="Auth Service - NexusEnroll")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

class SignupStudentIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    department_id: int
    qualifications: list[str] = []

class LoginIn(BaseModel):
    email: EmailStr
    password: str

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.now(TIMEZONE) + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

@app.post("/signup/student")
def signup_student(payload: SignupStudentIn):
    conn = db(); cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users(name,email,password_hash,role,department_id,created_at) VALUES(?,?,?,?,?,?)",
                    (payload.name, payload.email, pwd_context.hash(payload.password), "student",
                     payload.department_id, datetime.now(TIMEZONE).isoformat()))
        user_id = cur.lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")

    # Create Student profile in Student Service
    try:
        r = requests.post(f"{STUDENT_SERVICE_URL}/students",
                          json={
                              "user_id": user_id,
                              "name": payload.name,
                              "email": payload.email,
                              "department_id": payload.department_id,
                              "qualifications": payload.qualifications
                          }, timeout=5)
        if r.status_code >= 300:
            raise Exception(r.text)
    except Exception as e:
        # rollback user if student profile failed
        cur.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.commit()
        raise HTTPException(status_code=500, detail=f"Student profile creation failed: {e}")
    finally:
        conn.close()

    return {"message": "Student account created", "user_id": user_id}

@app.post("/login")
def login(payload: LoginIn):
    conn = db(); cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email=? AND enabled=1", (payload.email,))
    row = cur.fetchone()
    if not row or not pwd_context.verify(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": str(row["id"]), "email": row["email"], "role": row["role"], "name": row["name"]})
    return {"access_token": token, "token_type": "bearer", "role": row["role"]}

@app.get("/whoami")
def whoami(authorization: str = ""):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = authorization.split(" ", 1)[1]
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return {"user_id": int(data["sub"]), "email": data["email"], "role": data["role"], "name": data.get("name")}
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

@app.get("/users/by-email/{email}")
def user_by_email(email: str):
    conn = db(); cur = conn.cursor()
    cur.execute("SELECT id,name,email,role,department_id,enabled,created_at FROM users WHERE email=?", (email,))
    row = cur.fetchone(); conn.close()
    if not row: raise HTTPException(status_code=404, detail="Not found")
    return dict(row)

# Simple helper endpoint to create instructor/student by admin if needed
class AdminCreateUserIn(BaseModel):
    name: str
    email: EmailStr
    role: str  # 'student' | 'instructor' | 'admin'
    password: str = "changeme123"
    department_id: int | None = None

@app.post("/admin/create_user")
def admin_create_user(payload: AdminCreateUserIn):
    if payload.role not in ("student", "instructor", "admin"):
        raise HTTPException(status_code=400, detail="Invalid role")
    conn = db(); cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users(name,email,password_hash,role,department_id,created_at) VALUES(?,?,?,?,?,?)",
                    (payload.name, payload.email, pwd_context.hash(payload.password), payload.role,
                     payload.department_id, datetime.now(TIMEZONE).isoformat()))
        user_id = cur.lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email already exists")
    finally:
        conn.close()
    return {"user_id": user_id}
