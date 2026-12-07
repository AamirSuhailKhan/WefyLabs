import asyncio
import asyncpg

async def check():
    conn = await asyncpg.connect("postgresql://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test")
    cols = await conn.fetch("""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = 'brokers'
        ORDER BY ordinal_position;
    """)
    print("Columns in brokers table:")
    for c in cols:
        print(f"  {c['column_name']} ({c['data_type']})")
    
    # Also check alembic_version table
    rev = await conn.fetch("SELECT * FROM alembic_version;")
    print("\nStamped alembic_version in DB:")
    for r in rev:
        print(f"  {r['version_num']}")
    await conn.close()

asyncio.run(check())

