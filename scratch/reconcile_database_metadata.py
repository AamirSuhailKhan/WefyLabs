import os
import sys

sys.path.insert(0, os.path.abspath("apps/api"))
os.environ["ENV"] = "testing"

from app.database import Base
# Import all model packages to ensure metadata completeness
import app.models

tables = Base.metadata.tables
print(f"Total SQLAlchemy Tables registered on Base.metadata: {len(tables)}")

# Group by prefix/domain
domains = {}
for name in sorted(tables.keys()):
    prefix = name.split("_")[0]
    domains[prefix] = domains.get(prefix, 0) + 1

print("\nTop Table Domains by count:")
for d, count in sorted(domains.items(), key=lambda x: x[1], reverse=True)[:15]:
    print(f"  {d}: {count} tables")

