import asyncio, json, sys, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'apps'/'api'))
from sqlalchemy.engine import make_url
from app.config import settings
import asyncpg

async def main():
    url=make_url(settings.DATABASE_URL)
    assert url.host=='127.0.0.1' and url.port==55432 and url.database=='wefylabs_master_test'
    original=await asyncpg.connect(url.render_as_string(hide_password=False).replace('+asyncpg',''))
    restored=await asyncpg.connect(url.set(database='wefylabs_restore_20261031_master').render_as_string(hide_password=False).replace('+asyncpg',''))
    result={'source':'local synthetic database','restored_database':'wefylabs_restore_20261031_master','tables':[], 'schema_checks':{}}
    try:
        tables=await original.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        for item in tables:
            table=item['tablename']
            quoted='"'+table.replace('"','""')+'"'
            sql=f"SELECT count(*) AS count, md5(coalesce(string_agg(row_to_json(t)::text,'|' ORDER BY row_to_json(t)::text),'')) AS digest FROM public.{quoted} t"
            before,after=await asyncio.gather(original.fetchrow(sql),restored.fetchrow(sql))
            result['tables'].append({'table':table,'count':before['count'],'digest':before['digest'],'matches':dict(before)==dict(after)})
        checks={
            'columns':"SELECT table_name,column_name,data_type,udt_name,is_nullable,column_default FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position",
            'indexes':"SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname",
            'constraints':"SELECT c.relname,con.conname,pg_get_constraintdef(con.oid) FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY c.relname,con.conname",
        }
        for name,sql in checks.items():
            a,b=await asyncio.gather(original.fetch(sql),restored.fetch(sql))
            result['schema_checks'][name]={'count':len(a),'matches':[tuple(x) for x in a]==[tuple(x) for x in b]}
            if result['schema_checks'][name]['matches'] is False:
                result['schema_checks'][name]['source_only']=[tuple(x) for x in a if tuple(x) not in {tuple(v) for v in b}]
                result['schema_checks'][name]['restore_only']=[tuple(x) for x in b if tuple(x) not in {tuple(v) for v in a}]
        constraints=result['schema_checks']['constraints']
        if not constraints['matches']:
            def normalize(expression):
                expression=re.sub(r"\('((?:[^']|'')*)'::character varying\)::text", r"'\1'::text", expression)
                expression=re.sub(r"'((?:[^']|'')*)'::character varying", r"'\1'::text", expression)
                return re.sub(r"\(ARRAY\[(.*?)\]\)::text\[\]", r"ARRAY[\1]", expression)
            source={(row[0],row[1]):row[2] for row in constraints['source_only']}
            target={(row[0],row[1]):row[2] for row in constraints['restore_only']}
            equivalent=source.keys()==target.keys() and all(normalize(expr)==normalize(target[key]) for key,expr in source.items())
            truth_cases=0
            for (table,name),expr in source.items():
                info=await original.fetchrow("SELECT pg_get_expr(c.conbin,c.conrelid) expression, a.attname FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=c.conkey[1] WHERE n.nspname='public' AND t.relname=$1 AND c.conname=$2",table,name)
                restored_info=await restored.fetchrow("SELECT pg_get_expr(c.conbin,c.conrelid) expression, a.attname FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=c.conkey[1] WHERE n.nspname='public' AND t.relname=$1 AND c.conname=$2",table,name)
                values=[None,'__INVALID_RESTORE_VERIFICATION__']+re.findall(r"'((?:[^']|'')*)'",expr)
                for value in values:
                    left=await original.fetchval('SELECT '+info['expression']+' FROM (SELECT $1::varchar AS "'+info['attname']+'") q',value)
                    right=await restored.fetchval('SELECT '+restored_info['expression']+' FROM (SELECT $1::varchar AS "'+restored_info['attname']+'") q',value)
                    equivalent=equivalent and left==right
                    truth_cases+=1
            constraints['textual_difference']='pg_dump moved varchar-array-to-text casts onto individual string constants'
            constraints['normalized_and_behavior_matches']=equivalent
            constraints['truth_table_cases']=truth_cases
        result['all_match']=all(t['matches'] for t in result['tables']) and all(t.get('normalized_and_behavior_matches',t['matches']) for t in result['schema_checks'].values())
        Path(__file__).with_name('master-backup-restore-evidence.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps({'tables_compared':len(tables),'schema_checks':{k:{field:value for field,value in v.items() if field not in ('source_only','restore_only')} for k,v in result['schema_checks'].items()},'all_match':result['all_match']}))
        assert result['all_match']
    finally:
        await original.close(); await restored.close()
asyncio.run(main())
