"""
Central configuration — the single source of truth for the whole platform.

Every module imports from here. Nothing hardcodes credentials or endpoints.
Values come from environment variables (set in docker-compose or a .env file)
with local-dev defaults, so the same code runs in a container or on the host.
"""

import os


def _env(key: str, default: str) -> str:
    return os.getenv(key, default)


class Storage:
    """MinIO object store — the lakehouse landing zone."""
    ENDPOINT = _env("MINIO_ENDPOINT", "http://minio:9000")
    ACCESS_KEY = _env("MINIO_ACCESS_KEY", "dev_user")
    SECRET_KEY = _env("MINIO_SECRET_KEY", "DevPassword123!")
    BUCKET = _env("MINIO_BUCKET", "talentpulse-lake")
    REGION = "us-east-1"

    # Medallion prefixes inside the bucket
    BRONZE = "bronze/"     # raw scraped payloads, immutable
    SILVER = "silver/"     # cleaned/structured (optional file mirror)
    PROCESSED = "_processed/"   # bronze files that succeeded
    FAILED = "_failed/"         # bronze files that errored


class Warehouse:
    """Postgres — the analytics warehouse (business data)."""
    HOST = _env("DB_HOST", "postgres")
    PORT = int(_env("DB_PORT", "5432"))
    NAME = _env("DB_NAME", "talentpulse")
    USER = _env("DB_USER", "analytics_user")
    PASSWORD = _env("DB_PASSWORD", "DevWarehousePassword2026!")

    @classmethod
    def dsn(cls) -> str:
        return (f"host={cls.HOST} port={cls.PORT} dbname={cls.NAME} "
                f"user={cls.USER} password={cls.PASSWORD}")


class LLM:
    """llama.cpp server (OpenAI-compatible) — local LLM used for extraction.

    Points at llama-server's /v1/chat/completions. Runs a small 3B model to
    fit modest hardware (4 vCore / 8 GB). Model file is mounted into the
    llama container as a volume, not baked into any image.
    """
    BASE_URL = _env("LLM_BASE_URL", "http://llama:8080/v1")
    MODEL = _env("LLM_MODEL", "local-3b")            # label only; server loads the mounted gguf
    MAX_CHARS = int(_env("LLM_MAX_CHARS", "4000"))   # truncate long pages
    TIMEOUT_S = int(_env("LLM_TIMEOUT_S", "180"))    # CPU inference is slow
    TEMPERATURE = float(_env("LLM_TEMPERATURE", "0.1"))


class Scrape:
    """Scraping behaviour — polite defaults."""
    USER_AGENT = _env(
        "SCRAPE_USER_AGENT",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    )
    MAX_CARDS = int(_env("SCRAPE_MAX_CARDS", "25"))
    MIN_DELAY = float(_env("SCRAPE_MIN_DELAY", "2.0"))
    MAX_DELAY = float(_env("SCRAPE_MAX_DELAY", "4.0"))
    NAV_TIMEOUT_MS = int(_env("SCRAPE_NAV_TIMEOUT_MS", "60000"))
