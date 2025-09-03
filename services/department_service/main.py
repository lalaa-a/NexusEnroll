from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import sqlite3, os
from pydantic import BaseModel
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Colombo")
DB_PATH = os.environ.get("NE_DEPT_DB", "department.db")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE)")
    conn.commit()
    c.execute("SELECT COUNT(*) as c FROM departments")
    if c.fetchone()["c"] == 0:
        c.executemany("INSERT INTO departments(name) VALUES(?)", [("Computer Science",), ("Business",), ("Engineering",)])
        conn.commit()
    conn.close()

init_db()

app = FastAPI(title="Department Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class DeptIn(BaseModel):
    name: str

@app.get("/departments")
def list_departments():
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM departments ORDER BY name")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

@app.post("/departments")
def add_department(payload: DeptIn):
    conn = db(); c = conn.cursor()
    try:
        c.execute("INSERT INTO departments(name) VALUES(?)", (payload.name,))
        conn.commit()
        return {"id": c.lastrowid, "name": payload.name}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Department exists")
    finally:
        conn.close()
