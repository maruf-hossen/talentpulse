-- TalentPulse warehouse schema (normalized)
-- Run order: this file first, then 002_views.sql.
-- Safe to re-run: everything uses IF NOT EXISTS.

-- ---------------------------------------------------------------------------
-- Reference / dimension tables
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS companies (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(255) UNIQUE NOT NULL,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skills (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(120) UNIQUE NOT NULL,   -- normalized lowercase, e.g. 'react'
    category    VARCHAR(60),                    -- e.g. 'frontend', 'database', 'language'
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------------
-- Fact table: one row per job posting
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS jobs (
    id                  SERIAL PRIMARY KEY,
    company_id          INT REFERENCES companies(id),
    title               VARCHAR(255) NOT NULL,   -- as posted
    standardized_title  VARCHAR(255),            -- LLM-normalized, e.g. 'Frontend Engineer'
    experience_years    INT,
    is_remote           BOOLEAN,
    source              VARCHAR(64) NOT NULL,    -- portal name, e.g. 'bdjobs'
    source_url          TEXT,
    content_hash        CHAR(64) UNIQUE,         -- dedup key (sha256 of raw content)
    posted_at           TIMESTAMP,               -- when scraped/ingested
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_jobs_source        ON jobs (source);
CREATE INDEX IF NOT EXISTS ix_jobs_company       ON jobs (company_id);
CREATE INDEX IF NOT EXISTS ix_jobs_std_title     ON jobs (standardized_title);

-- ---------------------------------------------------------------------------
-- Bridge table: many-to-many jobs <-> skills
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS job_skills (
    job_id      INT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    skill_id    INT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    PRIMARY KEY (job_id, skill_id)
);

CREATE INDEX IF NOT EXISTS ix_job_skills_skill ON job_skills (skill_id);

-- ---------------------------------------------------------------------------
-- Operational tables (control plane)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sources (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(120) UNIQUE NOT NULL,
    type          VARCHAR(20) NOT NULL,          -- 'playwright' | 'api'
    url           TEXT NOT NULL,
    card_selector TEXT,                           -- CSS selector for playwright; nullable
    enabled       BOOLEAN DEFAULT TRUE,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS job_run_logs (
    id          SERIAL PRIMARY KEY,
    run_id      VARCHAR(32),
    stage       VARCHAR(20),                      -- 'scrape' | 'process'
    file_key    VARCHAR(512),
    source      VARCHAR(64),
    status      VARCHAR(16),                      -- 'inserted' | 'skipped_dup' | 'failed'
    detail      TEXT,
    logged_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_run_logs_run ON job_run_logs (run_id);
