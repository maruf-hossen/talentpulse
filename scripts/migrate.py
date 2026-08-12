"""Apply SQL migrations in order. Run once at setup (or after schema changes)."""
import sys, glob, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tpcore.warehouse import db

for path in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "sql", "*.sql"))):
    print(f"applying {os.path.basename(path)} ...")
    db.run_sql_file(path)
print("migrations complete.")
