"""
Control-plane API. Thin HTTP layer over the platform package:
manage sources, trigger runs (background thread), read logs/stats,
and back the searchable job/skill explorer.
"""
import sys, os, threading, datetime
sys.path.insert(0, "/app")   # platform package mounted here in the container

from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tpcore.warehouse import db
from platform import pipeline

app = FastAPI(title="TalentPulse Control Plane")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_lock = threading.Lock()
_state = {"running": False}


class SourceIn(BaseModel):
    name: str
    url: str
    type: Optional[str] = None       # auto-detected at scrape time if omitted
    enabled: bool = True

class SourcePatch(BaseModel):
    enabled: Optional[bool] = None
    url: Optional[str] = None
    card_selector: Optional[str] = None


@app.get("/api/sources")
def list_sources():
    with db.cursor(commit=False) as cur:
        cur.execute("SELECT * FROM sources ORDER BY created_at DESC;")
        return cur.fetchall()

@app.post("/api/sources")
def add_source(s: SourceIn):
    with db.cursor() as cur:
        try:
            cur.execute("""INSERT INTO sources (name,type,url,enabled)
                           VALUES (%s,%s,%s,%s) RETURNING *;""",
                        (s.name, s.type, s.url, s.enabled))
            return cur.fetchone()
        except Exception:
            raise HTTPException(409, f"source '{s.name}' may already exist")

@app.patch("/api/sources/{sid}")
def patch_source(sid: int, p: SourcePatch):
    fields = {k: v for k, v in p.dict().items() if v is not None}
    if not fields:
        raise HTTPException(400, "nothing to update")
    sets = ", ".join(f"{k}=%s" for k in fields)
    with db.cursor() as cur:
        cur.execute(f"UPDATE sources SET {sets} WHERE id=%s RETURNING *;",
                    list(fields.values()) + [sid])
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "not found")
    return row

@app.delete("/api/sources/{sid}")
def delete_source(sid: int):
    with db.cursor() as cur:
        cur.execute("DELETE FROM sources WHERE id=%s;", (sid,))
    return {"deleted": sid}


def _bg(run_id):
    try:
        pipeline.run(run_id)
    finally:
        with _lock:
            _state["running"] = False

@app.post("/api/runs")
def trigger_run():
    with _lock:
        if _state["running"]:
            raise HTTPException(409, "a run is already in progress")
        _state["running"] = True
    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    threading.Thread(target=_bg, args=(run_id,), daemon=True).start()
    return {"run_id": run_id, "status": "started"}

@app.get("/api/runs")
def runs():
    with db.cursor(commit=False) as cur:
        cur.execute("""SELECT run_id, MIN(logged_at) started_at, MAX(logged_at) finished_at,
            COUNT(*) FILTER (WHERE status='inserted') inserted,
            COUNT(*) FILTER (WHERE status='skipped_dup') skipped,
            COUNT(*) FILTER (WHERE status='failed') failed
            FROM job_run_logs GROUP BY run_id ORDER BY started_at DESC LIMIT 20;""")
        rows = cur.fetchall()
    with _lock:
        running = _state["running"]
    return {"running": running, "runs": rows}

@app.get("/api/logs")
def logs(limit: int = 50):
    with db.cursor(commit=False) as cur:
        cur.execute("SELECT * FROM job_run_logs ORDER BY logged_at DESC LIMIT %s;", (limit,))
        return cur.fetchall()

@app.get("/api/stats")
def stats():
    with db.cursor(commit=False) as cur:
        cur.execute("SELECT COUNT(*) n FROM jobs;")
        jobs = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) n FROM skills;")
        skills = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) n FROM companies;")
        companies = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) n FROM sources WHERE enabled;")
        active = cur.fetchone()["n"]
    return {"jobs": jobs, "skills": skills, "companies": companies, "active_sources": active}

# ---- explorer endpoints ----
@app.get("/api/explore/skills")
def top_skills(limit: int = 20):
    with db.cursor(commit=False) as cur:
        cur.execute("SELECT skill, category, job_count, pct_of_jobs FROM gold_skill_demand LIMIT %s;", (limit,))
        return cur.fetchall()

@app.get("/api/explore/companies")
def top_companies(limit: int = 20):
    with db.cursor(commit=False) as cur:
        cur.execute("SELECT company, open_positions, remote_positions FROM gold_hiring_companies LIMIT %s;", (limit,))
        return cur.fetchall()

@app.get("/api/explore/jobs")
def search_jobs(q: str = "", skill: str = "", limit: int = 50):
    clauses, params = [], []
    if q:
        clauses.append("(LOWER(standardized_title) LIKE %s OR LOWER(company) LIKE %s)")
        params += [f"%{q.lower()}%", f"%{q.lower()}%"]
    if skill:
        clauses.append("%s = ANY(skills)")
        params.append(skill.lower())
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with db.cursor(commit=False) as cur:
        cur.execute(f"""SELECT standardized_title, company, experience_years, is_remote,
                        source, source_url, skills FROM gold_job_explorer {where}
                        ORDER BY posted_at DESC LIMIT %s;""", params)
        return cur.fetchall()

@app.get("/api/health")
def health():
    return {"ok": True}

app.mount("/", StaticFiles(directory="/app/control_plane/backend/static", html=True), name="static")
