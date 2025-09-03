from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import sqlite3, os

DB_PATH = os.environ.get("NE_INSTRUCTOR_DB", "instructor.db")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS instructors(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE
    )""")
    conn.commit()
    # Seed one
    c.execute("SELECT COUNT(*) as c FROM instructors")
    if c.fetchone()["c"] == 0:
        c.execute("INSERT INTO instructors(name,email) VALUES(?,?)", ("Mr. Tharindu", "tharindu@nexus.edu"))
        conn.commit()
    conn.close()
init_db()

app = FastAPI(title="Instructor Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class InstructorIn(BaseModel):
    name: str
    email: EmailStr

@app.post("/instructors")
def add_instructor(payload: InstructorIn):
    conn = db(); c = conn.cursor()
    try:
        c.execute("INSERT INTO instructors(name,email) VALUES(?,?)", (payload.name, payload.email))
        conn.commit(); iid = c.lastrowid
    except sqlite3.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))
    finally: conn.close()
    return {"id": iid}

@app.get("/instructors")
def list_instructors(q: str | None = None, by: str = Query(default="name")):
    key = "name" if by not in ("name","email","id") else ("email" if by=="email" else "id")
    conn = db(); c = conn.cursor()
    if q:
        c.execute(f"SELECT * FROM instructors WHERE {key} LIKE ? ORDER BY name", (f"%{q}%",))
    else:
        c.execute("SELECT * FROM instructors ORDER BY name")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

@app.get("/instructors/{iid}")
def get_one(iid: int):
    conn = db(); c = conn.cursor(); c.execute("SELECT * FROM instructors WHERE id=?", (iid,))
    r = c.fetchone(); conn.close()
    if not r: raise HTTPException(status_code=404, detail="Not found")
    return dict(r)
