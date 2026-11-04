import asyncio,json,sys
from pathlib import Path
from decimal import Decimal
import app.models
from app.database import Base
from app.config import settings
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
async def main():
    target=make_url(settings.DATABASE_URL)
    assert (target.host,target.port,target.database)==('wefylabs-master-postgres',5432,'wefylabs_master_test')
    report=json.loads(Path(sys.argv[1] if len(sys.argv)>1 else '/verification/master-schema-after-0057.json').read_text())
    result=[]
    engine=create_async_engine(settings.DATABASE_URL,poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(text('SET TRANSACTION READ ONLY'))
            for row in report['default_representation_differences']:
                column=Base.metadata.tables[row['table']].c[row['column']]
                value={**row}
                kind=str(column.type.compile(dialect=dialect()))
                if row['model'] is not None and row['database'] is not None:
                    assert row['model'] in ["'trial'","'AUTHENTICATED_NOT_ONBOARDED'","now() + interval '7 days'","'manual'","'pending'","'{}'","'new'","0.0","'[]'","'text'","'scheduled'","'INR'","'created'"]
                    equal=await connection.scalar(text(f"SELECT CAST(({row['model']}) AS {kind}) IS NOT DISTINCT FROM CAST(({row['database']}) AS {kind})"))
                    value['classification']='equivalent_cast' if equal else 'different_server_default'
                elif row['database'] is None:
                    value['classification']='missing_server_default'
                elif column.default is None:
                    value['classification']='database_only_no_client_default'
                elif column.default.is_scalar and isinstance(column.default.arg,(str,int,float,bool,Decimal)):
                    arg=column.default.arg
                    equal=await connection.scalar(text(f"SELECT CAST(:expected AS {kind}) IS NOT DISTINCT FROM CAST(({row['database']}) AS {kind})"),{'expected':arg})
                    value['classification']='database_default_matches_client' if equal else 'database_default_differs_client'
                    if not equal: value['client_default']=str(arg)
                elif getattr(column.default.arg,'__name__','') in ('dict','list'):
                    expected={} if column.default.arg.__name__=='dict' else []
                    actual=await connection.scalar(text(f"SELECT CAST(({row['database']}) AS jsonb)"))
                    if isinstance(actual,str): actual=json.loads(actual)
                    value['classification']='database_collection_matches_client' if actual==expected else 'database_collection_differs_client'
                else:
                    value['classification']='database_default_with_client_callable_or_expression'
                    value['client_default']=getattr(column.default.arg,'__name__',str(column.default.arg))
                result.append(value)
        from collections import Counter
        Path(sys.argv[2] if len(sys.argv)>2 else '/verification/master-schema-default-classification.json').write_text(json.dumps({'read_only':True,'counts':dict(Counter(r['classification'] for r in result)),'defaults':result},indent=2))
        print(json.dumps(dict(Counter(r['classification'] for r in result))))
        print(json.dumps([r for r in result if r['classification'] in ['database_only_no_client_default','database_default_differs_client','different_server_default','database_collection_differs_client']],indent=2))
    finally: await engine.dispose()
asyncio.run(main())
