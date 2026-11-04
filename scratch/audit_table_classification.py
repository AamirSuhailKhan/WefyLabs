import os
import sys

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

# Import all models to populate SQLAlchemy Base.metadata
import app.models
from app.database import Base

def audit_all_tables():
    metadata = Base.metadata
    tables = metadata.tables
    print(f"Total SQLAlchemy metadata tables: {len(tables)}")
    
    tenant_owned = []
    broker_scoped = []
    child_tenant_scoped = []
    system_global = []
    
    tenant_cols = {"organization_id", "org_id"}
    broker_cols = {"broker_id", "user_id", "agent_id", "created_by_id"}
    
    for t_name, table in sorted(tables.items()):
        col_names = {c.name for c in table.columns}
        
        # Check direct tenant column
        if tenant_cols.intersection(col_names):
            tenant_owned.append(t_name)
        elif broker_cols.intersection(col_names):
            broker_scoped.append(t_name)
        else:
            # Check foreign keys to tenant or broker tables
            has_tenant_fk = False
            for fk in table.foreign_keys:
                target_table = fk.column.table.name
                if target_table in ["organizations", "brokers", "leads", "deals", "contacts"]:
                    has_tenant_fk = True
                    break
            if has_tenant_fk:
                child_tenant_scoped.append(t_name)
            else:
                system_global.append(t_name)
                
    total_tenant_protected = len(tenant_owned) + len(broker_scoped) + len(child_tenant_scoped)
    print("\n--- TABLE CLASSIFICATION BREAKDOWN ---")
    print(f"Direct Organization-Scoped Tables (organization_id): {len(tenant_owned)}")
    print(f"Direct Broker/Agent-Scoped Tables (broker_id):      {len(broker_scoped)}")
    print(f"Child Entity Scoped Tables (FK to Tenant Entity):   {len(child_tenant_scoped)}")
    print(f"Total Multi-Tenant Protected Tables:               {total_tenant_protected}")
    print(f"System Global / Reference / Lookup Tables:          {len(system_global)}")
    print(f"Total Tables in Registry:                           {len(tables)}")
    print("--------------------------------------\n")
    
    print("Sample System/Global Tables (first 10):", system_global[:10])

if __name__ == "__main__":
    audit_all_tables()
