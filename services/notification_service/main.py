from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3, os
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Colombo")
DB_PATH = os.environ.get("NE_NOTIFY_DB", "notification.db")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS instructor_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        instructor_email TEXT,
        description_text TEXT,
        prereq_text TEXT,
        capacity_change INTEGER,
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT,
        payload TEXT,
        created_at TEXT
    )""")
    conn.commit(); conn.close()
init_db()

app = FastAPI(title="Notification Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class RequestIn(BaseModel):
    instructor_email: str
    description_text: str | None = ""
    prereq_text: str | None = ""
    capacity_change: int | None = None

@app.post("/requests")
def create_request(payload: RequestIn):
    conn = db(); c = conn.cursor()
    c.execute("""INSERT INTO instructor_requests(instructor_email,description_text,prereq_text,capacity_change,created_at)
                 VALUES(?,?,?,?,?)""",
              (payload.instructor_email, payload.description_text, payload.prereq_text, payload.capacity_change, datetime.now(TIMEZONE).isoformat()))
    conn.commit()
    # create admin-visible notification
    c.execute("INSERT INTO notifications(type,payload,created_at) VALUES(?,?,?)",
              ("instructor_request", f"{payload.model_dump_json()}", datetime.now(TIMEZONE).isoformat()))
    conn.commit(); conn.close()
    return {"ok": True}

@app.get("/admin/requests")
def admin_requests():
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM instructor_requests ORDER BY id DESC")
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

@app.get("/instructor/requests")
def instructor_requests(email: str):
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM instructor_requests WHERE instructor_email=? ORDER BY id DESC", (email,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

class NotifyIn(BaseModel):
    type: str
    payload: dict

@app.post("/notifications")
def add_notification(payload: NotifyIn):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO notifications(type,payload,created_at) VALUES(?,?,?)",
              (payload.type, json.dumps(payload.payload), datetime.now(TIMEZONE).isoformat()))
    conn.commit(); conn.close()
    return {"ok": True}
