import sys
import os
import json

sys.path.insert(0, os.path.abspath("apps/api"))

from app.models import Base
# Import all models to ensure metadata is fully populated
import app.models

def audit_models():
    tables = Base.metadata.tables
    print(f"Total SQLAlchemy models/tables registered on Base: {len(tables)}")
    
    table_summary = {}
    for t_name, table in sorted(tables.items()):
        cols = []
        for c in table.columns:
            cols.append({
                "name": c.name,
                "type": str(c.type),
                "nullable": c.nullable,
                "primary_key": c.primary_key
            })
        fks = []
        for fk in table.foreign_keys:
            fks.append({
                "column": fk.parent.name,
                "target": fk.target_fullname,
                "ondelete": fk.ondelete
            })
        table_summary[t_name] = {
            "columns_count": len(cols),
            "foreign_keys_count": len(fks),
            "columns": cols,
            "foreign_keys": fks
        }

    with open("scratch/sqlalchemy_model_inventory.json", "w") as f:
        json.dump(table_summary, f, indent=2)

    print(f"Dumped model inventory to scratch/sqlalchemy_model_inventory.json")

    # Check key models
    key_tables = ["brokers", "organizations", "leads", "properties", "source_attributions", "deals", "appointments", "workflows"]
    print("\n--- Key Model Checks ---")
    for kt in key_tables:
        if kt in tables:
            t = tables[kt]
            print(f"Table '{kt}': {len(t.columns)} columns, {len(t.foreign_keys)} FKs")
        else:
            print(f"Table '{kt}' NOT registered in Base.metadata!")

if __name__ == "__main__":
    audit_models()

