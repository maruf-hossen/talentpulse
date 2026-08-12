"""
Pipeline orchestration — one full run.

run(run_id):
  1. read enabled sources (name + url) from the warehouse
  2. scrape each -> bronze  (auto API/browser + heuristic block detection)
  3. process every bronze file:
       - dedup by content hash
       - if flagged needs_llm_split -> extract_many (LLM splits the page)
         else                       -> extract_one
       - load each job into the normalized warehouse
       - move file to _processed/ or _failed/, log every outcome
"""

import hashlib
import logging
import datetime

from tpcore.config.settings import Storage
from tpcore.storage import lake
from tpcore.warehouse import db
from tpcore.ingestion import scraper
from tpcore.transform import extract as tx_extract
from tpcore.transform import load as tx_load

log = logging.getLogger("pipeline")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _log(cur, run_id, stage, file_key, source, status, detail):
    cur.execute(
        """INSERT INTO job_run_logs (run_id, stage, file_key, source, status, detail)
           VALUES (%s,%s,%s,%s,%s,%s);""",
        (run_id, stage, file_key, source, status, (detail or "")[:2000]),
    )


def _scrape_stage(run_id, s3):
    with db.cursor() as cur:
        cur.execute("SELECT name, type, url FROM sources WHERE enabled ORDER BY id;")
        sources = cur.fetchall()
    for src in sources:
        try:
            n = scraper.scrape_source(dict(src), s3)
            with db.cursor() as cur:
                _log(cur, run_id, "scrape", f"scrape:{src['name']}", src["name"], "inserted", f"{n} objects")
            log.info("scraped %s -> %d objects", src["name"], n)
        except Exception as e:
            with db.cursor() as cur:
                _log(cur, run_id, "scrape", f"scrape:{src['name']}", src["name"], "failed", str(e))
            log.error("scrape failed %s: %s", src["name"], e)


def _process_file(cur, run_id, key, s3):
    raw = lake.read_json(key, s3)
    source = raw.get("source", "unknown")

    if raw.get("needs_llm_split"):
        extracts = tx_extract.extract_many(raw)          # whole page -> many jobs
    else:
        extracts = [tx_extract.extract_one(raw)]         # already one job

    inserted = skipped = 0
    for ex in extracts:
        # hash per extracted job so each dedupes independently
        basis = source + "|" + (ex.get("standardized_title") or "") + "|" + (ex.get("company") or "") \
                + "|" + ",".join(sorted(ex.get("detected_skills") or []))
        h = _hash(basis)
        cur.execute("SELECT id FROM jobs WHERE content_hash=%s", (h,))
        if cur.fetchone():
            skipped += 1
            continue
        status = tx_load.load_job(cur, ex, raw, h)
        if status == "inserted":
            inserted += 1
        else:
            skipped += 1

    lake.move(key, Storage.PROCESSED, s3)
    detail = f"{inserted} inserted, {skipped} skipped"
    _log(cur, run_id, "process", key, source,
         "inserted" if inserted else "skipped_dup", detail)
    return inserted, skipped


def _process_stage(run_id, s3):
    keys = lake.list_bronze(s3)
    log.info("processing %d bronze files", len(keys))
    for key in keys:
        with db.cursor() as cur:
            try:
                ins, skp = _process_file(cur, run_id, key, s3)
                log.info("%s -> %d inserted, %d skipped", key, ins, skp)
            except Exception as e:
                try:
                    lake.move(key, Storage.FAILED, s3)
                except Exception:
                    pass
                _log(cur, run_id, "process", key, "unknown", "failed", str(e))
                log.error("failed %s: %s", key, e)


def run(run_id: str = None) -> str:
    run_id = run_id or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    s3 = lake.ensure_bucket()
    log.info("=== run %s start ===", run_id)
    _scrape_stage(run_id, s3)
    _process_stage(run_id, s3)
    log.info("=== run %s done ===", run_id)
    return run_id
