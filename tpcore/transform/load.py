"""
Load layer — write a structured extract into the normalized warehouse.

Handles the dimension upserts (company, skills) and the fact + bridge rows.
Idempotent via jobs.content_hash: the same posting never inserts twice.
"""

import re


def _norm_skill(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def upsert_company(cur, name: str):
    name = (name or "").strip()
    if not name:
        return None
    cur.execute(
        """INSERT INTO companies (name) VALUES (%s)
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id;""",
        (name,),
    )
    return cur.fetchone()["id"]


def upsert_skill(cur, name: str):
    n = _norm_skill(name)
    if not n:
        return None
    cur.execute(
        """INSERT INTO skills (name) VALUES (%s)
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id;""",
        (n,),
    )
    return cur.fetchone()["id"]


def load_job(cur, extract: dict, raw: dict, content_hash: str) -> str:
    """Insert one job + its skills. Returns 'inserted' or 'skipped_dup'."""
    cur.execute("SELECT id FROM jobs WHERE content_hash = %s", (content_hash,))
    if cur.fetchone():
        return "skipped_dup"

    company_id = upsert_company(cur, extract.get("company"))

    cur.execute(
        """INSERT INTO jobs
             (company_id, title, standardized_title, experience_years,
              is_remote, source, source_url, content_hash, posted_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s, NOW())
           ON CONFLICT (content_hash) DO NOTHING
           RETURNING id;""",
        (
            company_id,
            (extract.get("standardized_title") or raw.get("page_title") or "Unknown")[:255],
            (extract.get("standardized_title") or "")[:255] or None,
            extract.get("experience_years_required"),
            extract.get("is_remote_friendly"),
            raw.get("source", "unknown"),
            raw.get("source_url"),
            content_hash,
        ),
    )
    row = cur.fetchone()
    if not row:
        return "skipped_dup"
    job_id = row["id"]

    for skill in (extract.get("detected_skills") or []):
        sid = upsert_skill(cur, skill)
        if sid:
            cur.execute(
                """INSERT INTO job_skills (job_id, skill_id) VALUES (%s,%s)
                   ON CONFLICT DO NOTHING;""",
                (job_id, sid),
            )
    return "inserted"
