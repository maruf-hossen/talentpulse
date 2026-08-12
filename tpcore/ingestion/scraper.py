"""
Ingestion layer — auto-detecting, selector-free scraping into bronze.

You give it only a URL. It decides:
  1. API vs browser  — sniff the response (JSON -> api, HTML -> browser)
  2. how to split jobs — heuristic repeating-block detection first;
     if that finds too few blocks, the pipeline falls back to whole-page
     LLM extraction (handled in the transform layer).

Each detected job block is written as one bronze object. If no blocks are
found, the whole page is written as a single bronze object flagged
needs_llm_split=True so the transform step knows to multi-extract.
"""

import time
import random
import datetime

import requests

from tpcore.config.settings import Scrape
from tpcore.storage import lake


def _payload(source, url, title, text, needs_llm_split=False):
    return {
        "source": source,
        "source_url": url,
        "scraped_at": datetime.datetime.utcnow().isoformat(),
        "page_title": title,
        "raw_text_content": text,
        "needs_llm_split": needs_llm_split,
    }


def sniff(url: str) -> str:
    """Return 'api' if the URL yields JSON, else 'browser'."""
    try:
        r = requests.get(url, headers={"User-Agent": Scrape.USER_AGENT}, timeout=20)
        ctype = r.headers.get("Content-Type", "")
        if "application/json" in ctype:
            return "api"
        # some APIs mislabel content-type; try parsing
        try:
            r.json()
            return "api"
        except Exception:
            return "browser"
    except Exception:
        return "browser"


def scrape_api(name: str, url: str, s3) -> int:
    r = requests.get(url, headers={"User-Agent": Scrape.USER_AGENT}, timeout=30)
    r.raise_for_status()
    data = r.json()
    items = data[1:1 + Scrape.MAX_CARDS] if isinstance(data, list) else [data]
    n = 0
    for job in items:
        if not isinstance(job, dict):
            continue
        title = job.get("position") or job.get("title") or ""
        company = job.get("company") or ""
        desc = job.get("description") or ""
        tags = ", ".join(job.get("tags", []) or [])
        text = f"{title} at {company}\nTags: {tags}\n\n{desc}"
        lake.put_bronze(_payload(name, job.get("url", url), f"{title} - {company}".strip(" -"), text), name, s3)
        n += 1
    return n


# JavaScript that finds the repeating "job card" container heuristically:
# the element whose direct children are numerous and structurally similar.
_DETECT_JS = r"""
() => {
  function sig(el){
    // structural signature: tag + class-count of children, one level deep
    return Array.from(el.children).map(c => c.tagName + '.' + c.classList.length).join(',');
  }
  let best = null, bestScore = 0;
  const nodes = document.querySelectorAll('body *');
  for (const el of nodes) {
    const kids = Array.from(el.children);
    if (kids.length < 4) continue;                 // need a real list
    // group children by tag; the dominant repeated tag count is the score
    const counts = {};
    for (const k of kids) counts[k.tagName] = (counts[k.tagName]||0)+1;
    const top = Math.max(...Object.values(counts));
    const text = (el.innerText||'').length;
    // prefer many similar children AND substantial text
    const score = top * Math.min(text, 20000) / 1000;
    if (top >= 5 && score > bestScore) { bestScore = score; best = el; }
  }
  if (!best) return [];
  // return the text of each repeated child as a candidate job card
  const domTag = {};
  for (const k of best.children) domTag[k.tagName]=(domTag[k.tagName]||0)+1;
  const dominant = Object.entries(domTag).sort((a,b)=>b[1]-a[1])[0][0];
  return Array.from(best.children)
    .filter(k => k.tagName === dominant)
    .map(k => (k.innerText||'').trim())
    .filter(t => t.length > 40);                   // drop tiny/empty blocks
}
"""


def scrape_browser(name: str, url: str, s3) -> int:
    """Render with Playwright, try heuristic block detection, write bronze.

    If the heuristic yields >= MIN_BLOCKS cards, write one bronze doc per card.
    Otherwise write the whole page once with needs_llm_split=True so the
    transform step will LLM-split it into multiple jobs.
    """
    from playwright.sync_api import sync_playwright
    MIN_BLOCKS = 3
    n = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(user_agent=Scrape.USER_AGENT)
        page = ctx.new_page()
        page.goto(url, wait_until="networkidle", timeout=Scrape.NAV_TIMEOUT_MS)
        time.sleep(random.uniform(Scrape.MIN_DELAY, Scrape.MAX_DELAY))
        title = page.title()

        try:
            blocks = page.evaluate(_DETECT_JS) or []
        except Exception:
            blocks = []
        blocks = blocks[:Scrape.MAX_CARDS]

        if len(blocks) >= MIN_BLOCKS:
            for text in blocks:
                lake.put_bronze(_payload(name, url, title, text), name, s3)
                n += 1
        else:
            body = page.locator("body").inner_text()
            lake.put_bronze(_payload(name, url, title, body, needs_llm_split=True), name, s3)
            n += 1

        ctx.close(); browser.close()
    return n


def scrape_source(src: dict, s3) -> int:
    """Fully automatic: sniff type from the URL, then scrape.

    `src` needs only {name, url}. Any stored `type` is used as a hint but the
    sniff decides, so adding a source requires no type/selector.
    """
    url = src["url"]
    name = src["name"]
    kind = src.get("type") or sniff(url)
    if kind == "api":
        return scrape_api(name, url, s3)
    return scrape_browser(name, url, s3)
