"""Seed starter sources. Only name + url are needed — type is auto-detected."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tpcore.warehouse import db

SEED = [
    ("bdjobs-it", "https://jobs.bdjobs.com/jobsearch.asp?fcat=8"),
    ("remoteok", "https://remoteok.com/api"),
]
with db.cursor() as cur:
    for name, url in SEED:
        cur.execute("""INSERT INTO sources (name, url) VALUES (%s,%s)
                       ON CONFLICT (name) DO NOTHING;""", (name, url))
print("seeded sources.")
