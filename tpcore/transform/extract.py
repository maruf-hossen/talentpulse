"""
Transform layer — LLM extraction via llama.cpp (OpenAI-compatible server).

Talks to llama-server's /v1/chat/completions. Two modes:
  extract_one(payload) -> one structured job
  extract_many(payload)-> list of jobs (whole-page LLM split fallback)

We ask for JSON and parse defensively, because small models occasionally wrap
JSON in prose. A json_schema response_format is sent as a hint; if the server
ignores it we still recover the JSON from the text.
"""

import re
import json

import requests

from tpcore.config.settings import LLM

# Pydantic-style JSON schemas described inline for the prompt / response_format
_ONE_SCHEMA = {
    "type": "object",
    "properties": {
        "standardized_title": {"type": "string"},
        "company": {"type": "string"},
        "detected_skills": {"type": "array", "items": {"type": "string"}},
        "experience_years_required": {"type": "integer"},
        "is_remote_friendly": {"type": "boolean"},
    },
    "required": ["standardized_title", "company", "detected_skills", "is_remote_friendly"],
}

_MANY_SCHEMA = {
    "type": "object",
    "properties": {"jobs": {"type": "array", "items": _ONE_SCHEMA}},
    "required": ["jobs"],
}


def _chat(prompt: str, schema: dict) -> str:
    """Call llama-server; return the assistant message content (string)."""
    body = {
        "model": LLM.MODEL,
        "temperature": LLM.TEMPERATURE,
        "messages": [
            {"role": "system", "content": "You output only valid JSON. No prose, no markdown fences."},
            {"role": "user", "content": prompt},
        ],
        # llama.cpp honours this when built with grammar support; harmless otherwise
        "response_format": {"type": "json_object"},
    }
    r = requests.post(f"{LLM.BASE_URL}/chat/completions", json=body, timeout=LLM.TIMEOUT_S)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _parse_json(text: str) -> dict:
    """Extract a JSON object from possibly-noisy model output."""
    text = text.strip()
    # strip ```json fences if present
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except Exception:
        # last resort: grab the outermost {...}
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def extract_one(raw_payload: dict) -> dict:
    text = (raw_payload.get("raw_text_content") or "")[:LLM.MAX_CHARS]
    prompt = (
        "Extract ONE job posting into JSON with keys: standardized_title, "
        "company, detected_skills (array of real tech skills only), "
        "experience_years_required (int, 0 if fresher), is_remote_friendly "
        "(bool). Job posting:\n\n" + text
    )
    return _parse_json(_chat(prompt, _ONE_SCHEMA))


def extract_many(raw_payload: dict) -> list:
    text = (raw_payload.get("raw_text_content") or "")[:LLM.MAX_CHARS]
    prompt = (
        "This page may contain SEVERAL job postings. Return JSON {\"jobs\": [...]} "
        "where each item has keys: standardized_title, company, detected_skills "
        "(array of real tech skills only), experience_years_required (int), "
        "is_remote_friendly (bool). Find every distinct posting.\n\nPAGE:\n" + text
    )
    data = _parse_json(_chat(prompt, _MANY_SCHEMA))
    return data.get("jobs", []) if isinstance(data, dict) else []
