"""Read-only catalog comparison for the retained V11 synthetic restore."""
import hashlib
import json
import os
from pathlib import Path
import re

import asyncpg
import pytest
from sqlalchemy.engine import make_url


@pytest.mark.asyncio
async def test_restored_catalog():
    if os.getenv("V6_LOCAL_POSTGRES_ALLOWED") != "1":
        pytest.skip("Owned PostgreSQL only")
    url = make_url(os.environ["DATABASE_URL"])
    assert url.host == "127.0.0.1" and url.database == "wefylabs_v6"
    root = Path(__file__).resolve().parents[2]
    evidence = root / "docs/neon/evidence"
    report = json.loads((evidence / "v11-rehearsal-result.json").read_text())
    assert report["status"] == "PASS"
    source = report["source_database"]
    assert re.fullmatch("neon_rehearsal_[a-f0-9]{32}", source)
    target = report["restored_database"]
    assert target == source.replace("rehearsal", "restored")
    dump = root / "backups/neon" / (source + ".dump")
    assert hashlib.sha256(dump.read_bytes()).hexdigest() == report["dump_sha256"]
    queries = {
        "indexes": """SELECT tablename,indexname,indexdef FROM pg_indexes
                      WHERE schemaname='public' ORDER BY 1,2""",
        "triggers": """SELECT pg_get_triggerdef(oid) FROM pg_trigger
                       WHERE NOT tgisinternal AND tgrelid IN
                       (SELECT oid FROM pg_class WHERE relnamespace='public'::regnamespace)
                       ORDER BY 1""",
        "views": "SELECT viewname,definition FROM pg_views WHERE schemaname='public' ORDER BY 1",
        "policies": """SELECT tablename,policyname,roles,cmd,qual,with_check FROM pg_policies
                       WHERE schemaname='public' ORDER BY 1,2""",
        "functions": """SELECT pg_get_functiondef(oid) FROM pg_proc
                        WHERE pronamespace='public'::regnamespace AND prokind IN ('f','p')
                        ORDER BY 1""",
    }
    async def read(name):
        db = await asyncpg.connect(host=url.host, port=url.port, database=name,
                                   user=url.username, password=url.password, timeout=10)
        try:
            async with db.transaction(readonly=True):
                assert await db.fetchval("select current_database()") == name
                assert await db.fetchval("select version_num from alembic_version") == report["migration_head"]
                return {k: [tuple(row) for row in await db.fetch(q)] for k, q in queries.items()}
        finally:
            await db.close()

    before, after = await read(source), await read(target)
    for key, rows in before.items():
        assert len(rows) == len(after[key])
        assert sum(a != b for a, b in zip(rows, after[key])) == 0, key
    summary = {k: len(rows) for k, rows in before.items()}
    assert summary["indexes"] > 0
    (evidence / "v11-catalog-parity.json").write_text(json.dumps(summary, indent=2))
