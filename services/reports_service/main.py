from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import requests, os
from pydantic import BaseModel

CATALOG_URL = os.environ.get("NE_CATALOG_URL", "http://127.0.0.1:8003")
ENROLL_URL  = os.environ.get("NE_ENROLL_URL", "http://127.0.0.1:8006")

app = FastAPI(title="Reports Service - NexusEnroll")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/reports/capacity")
def courses_over_capacity(department_id: int, threshold: float = 0.9):
    courses = requests.get(f"{CATALOG_URL}/courses", params={"department_id": department_id}).json()
    result=[]
    for c in courses:
        ratio = 1 - (c["available_seats"] / max(c["total_capacity"], 1))
        if ratio >= threshold:
            result.append({
                "course_id": c["id"],
                "course_name": c["name"],
                "capacity": c["total_capacity"],
                "enrolled": c["total_capacity"] - c["available_seats"],
                "utilization": round(ratio*100,2)
            })
    return sorted(result, key=lambda x: x["utilization"], reverse=True)

@app.get("/reports/enrollment-stats")
def enrollment_stats(semester: int):
    enrollments = requests.get(f"{ENROLL_URL}/enrollments/student/0", params={"semester": semester}).json()  # placeholder call
    # The above endpoint needs student-specific query; fetch all by course via roster aggregation
    # We'll compute popularity from rosters:
    courses = requests.get(f"{CATALOG_URL}/courses").json()
    stats=[]
    for c in courses:
        roster = requests.get(f"{ENROLL_URL}/roster", params={"course_id": c["id"], "semester": semester}).json()
        stats.append({"course_id": c["id"], "course_name": c["name"], "enrolled": len(roster), "department_id": c["department_id"]})
    return stats

@app.get("/reports/faculty-workload")
def faculty_workload(semester: int):
    courses = requests.get(f"{CATALOG_URL}/courses").json()
    agg={}
    for c in courses:
        roster = requests.get(f"{ENROLL_URL}/roster", params={"course_id": c["id"], "semester": semester}).json()
        key = c["instructor_email"] or "unknown"
        agg.setdefault(key, 0)
        agg[key] += len(roster)
    return [{"instructor_email": k, "total_students": v} for k,v in agg.items()]

@app.get("/reports/course-popularity")
def popularity(semester: int):
    courses = requests.get(f"{CATALOG_URL}/courses").json()
    data=[]
    for c in courses:
        roster = requests.get(f"{ENROLL_URL}/roster", params={"course_id": c["id"], "semester": semester}).json()
        data.append({"course_id": c["id"], "course_name": c["name"], "enrolled": len(roster)})
    return sorted(data, key=lambda x: x["enrolled"], reverse=True)
