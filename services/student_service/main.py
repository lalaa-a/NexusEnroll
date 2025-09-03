from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import sqlite3, os, random, string

DB_PATH = os.environ.get("NE_STUDENT_DB", "student.db")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS students(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        student_ident TEXT UNIQUE,
        name TEXT,
        email TEXT UNIQUE,
        department_id INTEGER
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS student_qualifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        qualification_name TEXT
    )""")
    conn.commit(); conn.close()
init_db()

app = FastAPI(title="Student Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class StudentIn(BaseModel):
    user_id: int
    name: str
    email: EmailStr
    department_id: int
    qualifications: list[str] = []

def gen_ident():
    return "S" + "".join(random.choices(string.digits, k=7))

@app.post("/students")
def add_student(payload: StudentIn):
    conn = db(); c = conn.cursor()
    ident = gen_ident()
    try:
        c.execute("INSERT INTO students(user_id,student_ident,name,email,department_id) VALUES(?,?,?,?,?)",
                  (payload.user_id, ident, payload.name, payload.email, payload.department_id))
        sid = c.lastrowid
        for q in payload.qualifications:
            c.execute("INSERT INTO student_qualifications(student_id,qualification_name) VALUES(?,?)", (sid, q))
        conn.commit()
    except sqlite3.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))
    finally:
        conn.close()
    return {"student_id": sid, "student_ident": ident}

@app.get("/students")
def search_students(q: str | None = None, by: str = Query(default="name")):
    allowed = {"name": "name", "email": "email", "id": "student_ident"}
    key = allowed.get(by, "name")
    conn = db(); c = conn.cursor()
    if q:
        c.execute(f"SELECT * FROM students WHERE {key} LIKE ? ORDER BY name", (f"%{q}%",))
    else:
        c.execute("SELECT * FROM students ORDER BY name")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

@app.get("/students/by-user/{user_id}")
def get_by_user(user_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM students WHERE user_id=?", (user_id,))
    s = c.fetchone()
    if not s: 
        conn.close()
        raise HTTPException(status_code=404, detail="Student not found")
    c.execute("SELECT qualification_name FROM student_qualifications WHERE student_id=?", (s["id"],))
    quals = [r["qualification_name"] for r in c.fetchall()]
    res = dict(s); res["qualifications"] = quals
    conn.close()
    return res

@app.get("/students/by-email/{email}")
def get_by_email(email: str):
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM students WHERE email=?", (email,))
    s = c.fetchone()
    if not s:
        conn.close(); raise HTTPException(status_code=404, detail="Not found")
    c.execute("SELECT qualification_name FROM student_qualifications WHERE student_id=?", (s["id"],))
    quals = [r["qualification_name"] for r in c.fetchall()]
    res = dict(s); res["qualifications"] = quals
    conn.close()
    return res
