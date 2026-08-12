# TalentPulse — Bangladesh Tech Job Market Data Platform

A data platform that ingests public job postings, extracts structured insight
with a local LLM, and serves analytics for fresh CSE graduates: **which skills
are in demand** and **which companies are hiring**.

Built as a portfolio project demonstrating a real ingestion → lakehouse →
transform → warehouse → serving pipeline.

## Architecture

```
Job portals ──scrape──▶ Bronze (MinIO raw JSON)
                              │
                        LLM extract (Ollama)
                              ▼
                     Warehouse (Postgres, normalized)
                     companies · jobs · skills · job_skills
                              │
                        Gold views
                              ▼
              Superset dashboard  +  Explorer UI
```

Medallion layout in the lake:
- `bronze/<source>/…json` — raw scraped payloads (immutable)
- `_processed/…` — successfully ingested (archived)
- `_failed/…` — errored (kept for inspection)

## Project layout

```
 tpcore/                # the reusable tpcore package
  config/settings.py     # single source of truth for all config
  storage/lake.py        # MinIO client + medallion helpers
  warehouse/db.py        # Postgres connection helpers
  ingestion/scraper.py   # source-driven scraping -> bronze
  transform/extract.py   # LLM extraction (Ollama)
  transform/load.py      # upsert into normalized warehouse
  pipeline.py            # orchestrates one full run
sql/
  001_schema.sql         # normalized tables
  002_views.sql          # gold analytics views
control_plane/backend/   # FastAPI + React UI (explorer + management)
scripts/                 # migrate / seed / run CLI
docker/                  # Dockerfile + superset config
docker-compose.yml
```

## Setup

Prerequisites on the host: Docker + Docker Compose. The LLM runs as a
llama.cpp container inside the stack — no host Ollama needed. You just supply
a model file:

```bash
# put a 3B GGUF at models/model.gguf (see models/README.md)
# e.g. Llama 3.2 3B Instruct Q4_K_M — ~2.3 GB
```

Sized for modest hardware: on 4 vCore / 8 GB RAM, use a 3B (or 1B) model so
the whole stack fits alongside Postgres, MinIO, Superset, and the app.

### 1. Start the stack

```bash
docker compose up -d --build
```

### 2. Initialize the warehouse (one-time)

```bash
# create the superset metadata DB
docker exec -it tp_postgres psql -U analytics_user -d talentpulse -c "CREATE DATABASE superset_meta;"

# apply schema + views, seed starter sources
docker exec -it tp_app python scripts/migrate.py
docker exec -it tp_app python scripts/seed_sources.py

# initialize superset
docker exec -it tp_superset superset db upgrade
docker exec -it tp_superset superset init
docker exec -it tp_superset superset fab create-admin \
  --username admin --firstname Admin --lastname User \
  --email admin@talentpulse.local --password admin
docker compose restart superset
```

### Adding a source

Adding a job portal now needs only a **name and URL** — no scraper type, no
CSS selector. The pipeline sniffs whether the URL is a JSON API or an HTML
page, renders HTML with Playwright, and detects repeating job cards
heuristically; if it can't, it falls back to whole-page LLM extraction. Add
sources in the UI (Manage & ingest) or via `scripts/seed_sources.py`.

### 3. Run the pipeline

Either from the UI (Manage & ingest → Run all enabled sources) or CLI:

```bash
docker exec -it tp_app python scripts/run_pipeline.py
```

## Use

- **Explorer + control plane**: http://<host>:8000/
- **API docs**: http://<host>:8000/docs
- **Superset**: http://<host>:8088/  (admin / admin)
- **MinIO console**: http://<host>:9001/  (dev_user / DevPassword123!)

In Superset, connect the database
`postgresql+psycopg2://analytics_user:DevWarehousePassword2026%21@postgres:5432/talentpulse`
and build charts on the `gold_*` views.

## Design notes (for portfolio discussion)

- **Config centralization**: every credential/endpoint lives in
  `tpcore/config/settings.py`, read from env. No duplication across modules.
- **Medallion architecture**: raw (bronze) is never mutated; transforms are
  reproducible from bronze; the dashboard reads stable gold views, so
  reprocessing never breaks reporting.
- **Normalized model**: `companies`/`jobs`/`skills`/`job_skills` turns "top
  skills" and "who hires for X" into clean joins rather than string parsing.
- **Idempotency**: `jobs.content_hash` (sha256) + unique index means the same
  posting never double-counts, even across re-runs.
- **Observability**: every run writes to `job_run_logs` (chartable in Superset).
- **Separation of concerns**: the tpcore package holds logic; the control
  plane is a thin API over it; the CLI calls the same `pipeline.run()`.

## Ethics & scope

This ingests only public postings, at low volume, with polite delays, for a
non-commercial learning project. Respect each portal's terms of service; do not
raise volume or republish scraped content.
