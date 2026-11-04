import asyncio
import asyncpg

async def main():
    conn = await asyncpg.connect("postgresql://postgres:postgres@localhost:5432/postgres")
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = 'leadscore_isolated_test'")
        if not exists:
            await conn.execute("CREATE DATABASE leadscore_isolated_test")
            print("Successfully created isolated test database: leadscore_isolated_test")
        else:
            print("Isolated test database already exists: leadscore_isolated_test")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(main())

