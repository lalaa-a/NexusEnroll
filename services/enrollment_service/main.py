from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3, os, csv, io, requests, json
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Colombo")
DB_PATH = os.environ.get("NE_ENROLL_DB", "enrollment.db")
CATALOG_URL = os.environ.get("NE_CATALOG_URL", "http://127.0.0.1:8003")
STUDENT_URL = os.environ.get("NE_STUDENT_URL", "http://127.0.0.1:8004")
NOTIFY_URL = os.environ.get("NE_NOTIFY_URL", "http://127.0.0.1:8007")

SEMESTER_ANCHOR = datetime(2025,1,1,tzinfo=TIMEZONE)

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS finalizations(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_user_id INTEGER,
        semester_number INTEGER,
        finalized_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS enrollments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_user_id INTEGER,
        course_id TEXT,
        semester_number INTEGER,
        status TEXT,          -- 'enrolled'
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS waitlist(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_user_id INTEGER,
        course_id TEXT,
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS grades(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_user_id INTEGER,
        course_id TEXT,
        semester_number INTEGER,
        marks REAL,
        grade TEXT
    )""")
    conn.commit(); conn.close()

init_db()

app = FastAPI(title="Enrollment Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def now():
    return datetime.now(TIMEZONE)

def current_semester_number(at: datetime | None = None) -> int:
    at = at or now()
    months = (at.year - SEMESTER_ANCHOR.year) * 12 + (at.month - SEMESTER_ANCHOR.month)
    return (months // 3) + 1

@app.get("/semester/current")
def semester_current():
    n = current_semester_number()
    # naive baseline 3-month windows
    start_month = SEMESTER_ANCHOR.month + (n-1)*3
    year = SEMESTER_ANCHOR.year + (start_month-1)//12
    month = ((start_month-1)%12)+1
    start = datetime(year, month, 1, tzinfo=TIMEZONE)
    # end approximated as +3 months start of next
    end_month = month + 3
    end_year = year + (end_month-1)//12
    end_month = ((end_month-1)%12)+1
    end = datetime(end_year, end_month, 1, tzinfo=TIMEZONE)
    return {"number": n, "start": start.isoformat(), "end": end.isoformat()}

@app.get("/enrollments/student/{user_id}")
def list_student_enrollments(user_id: int, semester: int | None = None):
    conn = db(); c = conn.cursor()
    if semester: c.execute("SELECT * FROM enrollments WHERE student_user_id=? AND semester_number=?", (user_id, semester))
    else: c.execute("SELECT * FROM enrollments WHERE student_user_id=?", (user_id,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows

class EnrollIn(BaseModel):
    student_user_id: int
    course_id: str

def fetch_course(course_id: str):
    r = requests.get(f"{CATALOG_URL}/courses/{course_id}", timeout=5)
    if r.status_code != 200: raise HTTPException(status_code=404, detail="Course not found")
    return r.json()

def fetch_student(user_id: int):
    r = requests.get(f"{STUDENT_URL}/students/by-user/{user_id}", timeout=5)
    if r.status_code != 200: raise HTTPException(status_code=404, detail="Student not found")
    return r.json()

def schedules_overlap(a: list[dict], b: list[dict]) -> bool:
    # basic same-day time overlap check
    for sa in a:
        for sb in b:
            if sa["day"] == sb["day"]:
                a_start = int(sa["start"].replace(":",""))
                a_end   = int(sa["end"].replace(":",""))
                b_start = int(sb["start"].replace(":",""))
                b_end   = int(sb["end"].replace(":",""))
                if not (a_end <= b_start or b_end <= a_start):
                    return True
    return False

@app.post("/enroll")
def enroll(payload: EnrollIn):
    semester = current_semester_number()
    student = fetch_student(payload.student_user_id)
    course = fetch_course(payload.course_id)

    # prerequisite validation
    course_prereqs = set(course.get("prerequisites", []))
    student_quals = set(student.get("qualifications", []))
    if not course_prereqs.issubset(student_quals):
        raise HTTPException(status_code=409, detail="Missing prerequisite(s)")

    # time conflict validation
    conn = db(); c = conn.cursor()
    c.execute("SELECT course_id FROM enrollments WHERE student_user_id=? AND semester_number=?", (payload.student_user_id, semester))
    existing = [r["course_id"] for r in c.fetchall()]
    for cid in existing:
        ci = fetch_course(cid)
        if schedules_overlap(ci.get("schedule", []), course.get("schedule", [])):
            conn.close()
            raise HTTPException(status_code=409, detail="Time conflict with another enrolled course")

    # capacity reserve (atomic in Catalog)
    try:
        rr = requests.post(f"{CATALOG_URL}/courses/{payload.course_id}/reserve", timeout=5)
        if rr.status_code != 200:
            raise HTTPException(status_code=409, detail="Course full")
    except Exception as e:
        raise HTTPException(status_code=409, detail="Course full")

    try:
        c.execute("INSERT INTO enrollments(student_user_id,course_id,semester_number,status,created_at) VALUES(?,?,?,?,?)",
                  (payload.student_user_id, payload.course_id, semester, "enrolled", now().isoformat()))
        conn.commit()
    except sqlite3.IntegrityError:
        requests.post(f"{CATALOG_URL}/courses/{payload.course_id}/release", timeout=5)
        conn.close()
        raise HTTPException(status_code=409, detail="Already enrolled")
    conn.close()
    return {"ok": True, "semester": semester}

class CancelIn(BaseModel):
    student_user_id: int
    course_id: str

@app.post("/cancel")
def cancel(payload: CancelIn):
    semester = current_semester_number()
    # ensure not finalized
    conn = db(); c = conn.cursor()
    c.execute("SELECT 1 FROM finalizations WHERE student_user_id=? AND semester_number=?", (payload.student_user_id, semester))
    if c.fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="Semester already finalized; cannot cancel")

    c.execute("DELETE FROM enrollments WHERE student_user_id=? AND course_id=? AND semester_number=?",
              (payload.student_user_id, payload.course_id, semester))
    if c.rowcount == 0:
        conn.close(); raise HTTPException(status_code=404, detail="Enrollment not found")
    conn.commit(); conn.close()
    # release seat
    requests.post(f"{CATALOG_URL}/courses/{payload.course_id}/release", timeout=5)
    return {"ok": True}

class WaitlistIn(BaseModel):
    student_user_id: int
    course_id: str

@app.post("/waitlist")
def add_waitlist(payload: WaitlistIn):
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO waitlist(student_user_id,course_id,created_at) VALUES(?,?,?)",
              (payload.student_user_id, payload.course_id, now().isoformat()))
    conn.commit(); conn.close()
    # notify admin (example seat queue)
    try:
        requests.post(f"{NOTIFY_URL}/notifications", json={"type":"waitlist_add","payload":{"student_user_id":payload.student_user_id,"course_id":payload.course_id}}, timeout=5)
    except: pass
    return {"ok": True}

class FinalizeIn(BaseModel):
    student_user_id: int

@app.post("/finalize")
def finalize(payload: FinalizeIn):
    semester = current_semester_number()
    conn = db(); c = conn.cursor()
    c.execute("INSERT INTO finalizations(student_user_id,semester_number,finalized_at) VALUES(?,?,?)",
              (payload.student_user_id, semester, now().isoformat()))
    conn.commit(); conn.close()
    return {"ok": True, "semester": semester}

@app.get("/finalized/{user_id}")
def is_finalized(user_id: int, semester: int | None = None):
    semester = semester or current_semester_number()
    conn = db(); c = conn.cursor()
    c.execute("SELECT 1 FROM finalizations WHERE student_user_id=? AND semester_number=?", (user_id, semester))
    b = c.fetchone() is not None
    conn.close()
    return {"finalized": b, "semester": semester}

@app.get("/roster")
def course_roster(course_id: str, semester: int | None = None):
    semester = semester or current_semester_number()
    conn = db(); c = conn.cursor()
    c.execute("SELECT * FROM enrollments WHERE course_id=? AND semester_number=?", (course_id, semester))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    # enrich with student identity from Student Service
    result=[]
    for r in rows:
        try:
            s = requests.get(f"{STUDENT_URL}/students/by-user/{r['student_user_id']}", timeout=5).json()
            gq = {"student_user_id": r["student_user_id"], "course_id": course_id, "semester_number": semester}
            result.append({"student_id": s["student_ident"], "student_name": s["name"], "email": s["email"], "marks": get_grade_mark(r["student_user_id"], course_id, semester)})
        except Exception:
            result.append({"student_id": "N/A", "student_name": "N/A", "email": "N/A", "marks": None})
    return result

def get_grade_mark(student_user_id: int, course_id: str, semester: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT marks FROM grades WHERE student_user_id=? AND course_id=? AND semester_number=?",
              (student_user_id, course_id, semester))
    r = c.fetchone(); conn.close()
    return r["marks"] if r else None

@app.post("/grades/upload")
def upload_grades(course_id: str, semester: int | None = None, file: UploadFile = File(...)):
    semester = semester or current_semester_number()
    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))
    conn = db(); c = conn.cursor()
    for row in reader:
        email = row.get("email") or row.get("Email")
        marks = float(row.get("marks") or row.get("Marks") or 0)
        # fetch student by email
        rs = requests.get(f"{STUDENT_URL}/students/by-email/{email}", timeout=5)
        if rs.status_code != 200:
            continue
        stu = rs.json()
        # upsert
        c.execute("""INSERT INTO grades(student_user_id,course_id,semester_number,marks,grade)
                     VALUES(?,?,?,?,?)
                     ON CONFLICT DO NOTHING""", (stu["user_id"], course_id, semester, marks, to_letter(marks)))
        # or update
        c.execute("""UPDATE grades SET marks=?, grade=? WHERE student_user_id=? AND course_id=? AND semester_number=?""",
                  (marks, to_letter(marks), stu["user_id"], course_id, semester))
    conn.commit(); conn.close()
    return {"ok": True}

def to_letter(m: float):
    if m >= 80: return "A"
    if m >= 65: return "B"
    if m >= 50: return "C"
    if m >= 40: return "D"
    return "F"

@app.get("/grades/past/{user_id}")
def past_results(user_id: int):
    conn = db(); c = conn.cursor()
    c.execute("SELECT course_id, semester_number, grade FROM grades WHERE student_user_id=? ORDER BY semester_number", (user_id,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    # enrich with course name
    for r in rows:
        try:
            cr = requests.get(f"{CATALOG_URL}/courses/{r['course_id']}", timeout=5).json()
            r["course_name"] = cr["name"]
        except: r["course_name"]="Unknown"
    return rows
