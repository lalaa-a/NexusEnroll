from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3, json, os
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Colombo")
DB_PATH = os.environ.get("NE_CATALOG_DB", "catalog.db")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS qualifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS courses(
        id TEXT PRIMARY KEY,                 -- e.g., SCS1306
        name TEXT,
        description TEXT,
        department_id INTEGER,
        instructor_email TEXT,
        total_capacity INTEGER DEFAULT 50,
        available_seats INTEGER DEFAULT 50,
        schedule_json TEXT,                  -- JSON list of {day, start, end, location}
        prereq_json TEXT,                    -- JSON list of qualification names
        is_published INTEGER DEFAULT 1
    )""")
    conn.commit()

    # Seed qualifications and one course
    c.execute("SELECT COUNT(*) as c FROM qualifications")
    if c.fetchone()["c"] == 0:
        quals = [("Ordinary Level Exam",), ("Advanced Level Exam",), ("Aptitude Test",), ("BIT",)]
        c.executemany("INSERT INTO qualifications(name) VALUES(?)", quals)
        conn.commit()
    c.execute("SELECT COUNT(*) as c FROM courses")
    if c.fetchone()["c"] == 0:
        sched = json.dumps([
            {"day":"Wed","start":"10:30","end":"12:30","location":"Hall A"},
            {"day":"Fri","start":"15:00","end":"17:00","location":"Hall A"}
        ])
        prereq = json.dumps(["Ordinary Level Exam"])
        c.execute("""INSERT INTO courses(id,name,description,department_id,instructor_email,total_capacity,available_seats,
                    schedule_json,prereq_json,is_published)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  ("SCS1306","Software Architecture","Intro to software architecture patterns",
                   1,"tharindu@nexus.edu",50,50,sched,prereq,1))
        conn.commit()
    conn.close()

init_db()

app = FastAPI(title="Catalog Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class QualificationIn(BaseModel):
    name: str

class CourseIn(BaseModel):
    id: str
    name: str
    description: str
    department_id: int
    instructor_email: str
    total_capacity: int
    available_seats: int | None = None
    schedule: list[dict]   # [{"day":"Mon","start":"10:30","end":"12:30","location":"Hall A"}, ...]
    prerequisites: list[str]
    is_published: int = 1

def row_to_course(r):
    return {
        "id": r["id"], "name": r["name"], "description": r["description"],
        "department_id": r["department_id"], "instructor_email": r["instructor_email"],
        "total_capacity": r["total_capacity"], "available_seats": r["available_seats"],
        "schedule": json.loads(r["schedule_json"] or "[]"),
        "prerequisites": json.loads(r["prereq_json"] or "[]"),
        "is_published": r["is_published"]
    }

@app.get("/qualifications")
def list_qualifications():
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM qualifications ORDER BY name")
    rows = [dict(r) for r in c.fetchall()]; conn.close()
    return rows

@app.post("/qualifications")
def add_qualification(payload: QualificationIn):
    conn = db(); c = conn.cursor()
    try:
        c.execute("INSERT INTO qualifications(name) VALUES(?)", (payload.name,))
        conn.commit(); return {"id": c.lastrowid, "name": payload.name}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Qualification exists")
    finally: conn.close()

@app.get("/courses")
def list_courses(
    department_id: int | None = None,
    instructor_email: str | None = None,
    published: int | None = None,
    q: str | None = None
):
    conn = db(); c = conn.cursor()
    query = "SELECT * FROM courses WHERE 1=1"
    params=[]
    if department_id is not None:
        query += " AND department_id=?"; params.append(department_id)
    if instructor_email:
        query += " AND instructor_email=?"; params.append(instructor_email)
    if published is not None:
        query += " AND is_published=?"; params.append(published)
    if q:
        query += " AND (id LIKE ? OR name LIKE ?)"; params.extend([f"%{q}%", f"%{q}%"])
    query += " ORDER BY id"
    c.execute(query, params)
    rows = [row_to_course(r) for r in c.fetchall()]
    conn.close()
    return rows

@app.get("/courses/{course_id}")
def get_course(course_id: str):
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM courses WHERE id=?", (course_id,))
    r = c.fetchone(); conn.close()
    if not r: raise HTTPException(status_code=404, detail="Not found")
    return row_to_course(r)

@app.post("/courses")
def add_course(payload: CourseIn):
    conn = db(); c = conn.cursor()
    try:
        c.execute("""INSERT INTO courses(id,name,description,department_id,instructor_email,total_capacity,available_seats,
                  schedule_json,prereq_json,is_published)
                  VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (payload.id, payload.name, payload.description, payload.department_id,
                   payload.instructor_email, payload.total_capacity,
                   payload.available_seats if payload.available_seats is not None else payload.total_capacity,
                   json.dumps(payload.schedule), json.dumps(payload.prerequisites), payload.is_published))
        conn.commit()
    except sqlite3.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))
    finally: conn.close()
    return {"id": payload.id}

@app.put("/courses/{course_id}")
def edit_course(course_id: str, payload: CourseIn):
    conn = db(); c = conn.cursor()
    c.execute("""UPDATE courses SET name=?,description=?,department_id=?,instructor_email=?,total_capacity=?,
                 available_seats=?,schedule_json=?,prereq_json=?,is_published=? WHERE id=?""",
              (payload.name, payload.description, payload.department_id, payload.instructor_email,
               payload.total_capacity, payload.available_seats, json.dumps(payload.schedule),
               json.dumps(payload.prerequisites), payload.is_published, course_id))
    if c.rowcount == 0:
        raise HTTPException(status_code=404, detail="Not found")
    conn.commit(); conn.close()
    return {"id": course_id}

# atomic seat reserve/release used by Enrollment Service
@app.post("/courses/{course_id}/reserve")
def reserve_seat(course_id: str, count: int = 1):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE courses SET available_seats = available_seats - ? WHERE id=? AND available_seats >= ?",
              (count, course_id, count))
    if c.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=409, detail="No seats available")
    conn.commit(); conn.close()
    return {"ok": True}

@app.post("/courses/{course_id}/release")
def release_seat(course_id: str, count: int = 1):
    conn = db(); c = conn.cursor()
    c.execute("UPDATE courses SET available_seats = available_seats + ? WHERE id=?", (count, course_id))
    conn.commit(); conn.close()
    return {"ok": True}
