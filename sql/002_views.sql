-- TalentPulse gold layer: analytics views.
-- These are what Superset and the explorer read. Rebuilding raw data
-- never breaks the dashboard because it queries these stable views.

-- ---------------------------------------------------------------------------
-- Skills demand: how many job postings mention each skill.
-- Powers "what should I learn" — the headline fresh-grad question.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold_skill_demand AS
SELECT
    s.id            AS skill_id,
    s.name          AS skill,
    s.category      AS category,
    COUNT(js.job_id) AS job_count,
    ROUND(100.0 * COUNT(js.job_id) / NULLIF((SELECT COUNT(*) FROM jobs), 0), 1) AS pct_of_jobs
FROM skills s
LEFT JOIN job_skills js ON js.skill_id = s.id
GROUP BY s.id, s.name, s.category
ORDER BY job_count DESC;

-- ---------------------------------------------------------------------------
-- Hiring companies: how many postings each company has, and remote share.
-- Powers "who is hiring".
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold_hiring_companies AS
SELECT
    c.id            AS company_id,
    c.name          AS company,
    COUNT(j.id)     AS open_positions,
    COUNT(*) FILTER (WHERE j.is_remote) AS remote_positions
FROM companies c
JOIN jobs j ON j.company_id = c.id
GROUP BY c.id, c.name
ORDER BY open_positions DESC;

-- ---------------------------------------------------------------------------
-- Role summary: demand by standardized role title.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold_role_demand AS
SELECT
    COALESCE(standardized_title, title) AS role,
    COUNT(*)                            AS postings,
    ROUND(AVG(experience_years), 1)     AS avg_experience_years,
    COUNT(*) FILTER (WHERE is_remote)   AS remote_count
FROM jobs
GROUP BY COALESCE(standardized_title, title)
ORDER BY postings DESC;

-- ---------------------------------------------------------------------------
-- Skill x company: which companies want a given skill.
-- Powers the explorer's "companies hiring for React" drill-down.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold_skill_by_company AS
SELECT
    s.name          AS skill,
    c.name          AS company,
    COUNT(*)        AS postings
FROM job_skills js
JOIN skills s     ON s.id = js.skill_id
JOIN jobs j       ON j.id = js.job_id
JOIN companies c  ON c.id = j.company_id
GROUP BY s.name, c.name
ORDER BY postings DESC;

-- ---------------------------------------------------------------------------
-- Flat explorer view: one row per job with its skills as an array.
-- Powers the searchable job/skill explorer.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold_job_explorer AS
SELECT
    j.id,
    j.standardized_title,
    j.title,
    c.name          AS company,
    j.experience_years,
    j.is_remote,
    j.source,
    j.source_url,
    j.posted_at,
    COALESCE(ARRAY_AGG(s.name ORDER BY s.name) FILTER (WHERE s.name IS NOT NULL), '{}') AS skills
FROM jobs j
LEFT JOIN companies c  ON c.id = j.company_id
LEFT JOIN job_skills js ON js.job_id = j.id
LEFT JOIN skills s      ON s.id = js.skill_id
GROUP BY j.id, c.name;
