"""Synthetic local-only index comparison. All seed/schema changes roll back."""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps' / 'api'))
import asyncpg
from sqlalchemy.engine import make_url
from app.config import settings

async def main():
    url = make_url(settings.DATABASE_URL)
    assert url.host == '127.0.0.1' and url.port == 55432 and url.database == 'wefylabs_master_test'
    conn = await asyncpg.connect(url.render_as_string(hide_password=False).replace('postgresql+asyncpg://', 'postgresql://'))
    original = await conn.fetchval('SELECT count(*) FROM leads')
    result = {'dataset': {'synthetic_rows': 100000, 'tenants': 20, 'deleted_fraction': 'approximately 1/7'}, 'before_count': original, 'plans': []}
    tx = conn.transaction(); await tx.start()
    org = '40e21c9f-6923-4b22-a1f0-422ff37e82a9'
    broker = await conn.fetchval('SELECT broker_id FROM leads WHERE id=$1::uuid', '7936a3c7-a580-4a40-9ef5-7a7a875360cc')
    try:
        await conn.execute('CREATE TEMP TABLE master_benchmark_orgs (ordinal integer, id uuid) ON COMMIT DROP')
        await conn.execute('INSERT INTO master_benchmark_orgs VALUES (0, $1::uuid)', org)
        await conn.execute('INSERT INTO master_benchmark_orgs SELECT i, gen_random_uuid() FROM generate_series(1,19) i')
        await conn.execute("INSERT INTO organizations(id,name,slug,plan) SELECT id,'Synthetic index benchmark','bench-'||id::text,'pro' FROM master_benchmark_orgs WHERE ordinal>0")
        await conn.execute("""INSERT INTO leads
            SELECT (jsonb_populate_record(NULL::leads, to_jsonb(seed) || jsonb_build_object(
                'id',gen_random_uuid(),'phone','+1000'||lpad(i::text,10,'0'),'email',NULL,
                'organization_id',o.id,'name','Synthetic index benchmark',
                'created_at',now()-i*interval '1 second',
                'deleted_at',CASE WHEN i%7=0 THEN now() ELSE NULL END))).*
            FROM generate_series(1,100000) i JOIN master_benchmark_orgs o ON o.ordinal=i%20
            CROSS JOIN (SELECT * FROM leads WHERE id='7936a3c7-a580-4a40-9ef5-7a7a875360cc') seed""")
        await conn.execute('ANALYZE leads')
        queries = {
            'canonical_first_page': f"SELECT id,name,created_at FROM leads WHERE organization_id='{org}'::uuid AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 50",
            'canonical_offset_1000': f"SELECT id,name,created_at FROM leads WHERE organization_id='{org}'::uuid AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 50 OFFSET 1000",
            'legacy_dual_read': f"SELECT id,name,created_at FROM leads WHERE (organization_id='{org}'::uuid OR (organization_id IS NULL AND broker_id='{broker}'::uuid)) AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 50",
            'tenant_count': f"SELECT count(*) FROM leads WHERE organization_id='{org}'::uuid AND deleted_at IS NULL",
        }
        async def plans(mode):
            for repeat in range(6):
                for name, query in queries.items():
                    plan = json.loads(await conn.fetchval('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+query))[0]
                    result['plans'].append({'mode':mode,'query':name,'repeat':repeat,**plan})
        await plans('normal_with_index')
        await conn.execute('SAVEPOINT without_index')
        await conn.execute('DROP INDEX ix_leads_org_deleted_created')
        await plans('normal_without_index')
        result['blocking_pids'] = await conn.fetchval('SELECT pg_blocking_pids(pg_backend_pid())')
        await conn.execute('ROLLBACK TO SAVEPOINT without_index')
        await conn.execute('RELEASE SAVEPOINT without_index')
        await conn.execute('CREATE INDEX master_candidate_leads_active_page ON leads(organization_id, created_at DESC, id DESC) WHERE deleted_at IS NULL')
        await plans('normal_candidate_active_page')
        await conn.execute('SET LOCAL enable_seqscan=off')
        await plans('forced_diagnostic_only')
    finally:
        await tx.rollback()
        await conn.execute('ANALYZE leads')
        result['after_count'] = await conn.fetchval('SELECT count(*) FROM leads')
        result['index_restored'] = bool(await conn.fetchval("SELECT 1 FROM pg_indexes WHERE indexname='ix_leads_org_deleted_created'"))
        await conn.close()
    assert result['before_count'] == result['after_count'] and result['index_restored']
    target = Path(__file__).with_name('master-index-candidate-plans.json')
    target.write_text(json.dumps(result,indent=2),encoding='utf-8')
    for p in result['plans']:
        print(p['mode'],p['query'],p['Plan']['Node Type'],p['Execution Time'])
    print('Seed rolled back; lead count and index verified unchanged')

asyncio.run(main())
