import asyncio,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('apps/api').resolve()))
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from app.config import settings
from app.database import Base
import app.models
async def main():
 e=create_async_engine(settings.DATABASE_URL)
 async with e.connect() as c:
  def compare(conn):
   i=inspect(conn); cols=i.get_multi_columns(); tables=set(i.get_table_names()); missing={}
   for name,t in Base.metadata.tables.items():
    actual={x['name'] for x in cols.get((None,name),[])}
    absent=[{'column':x.name,'type':str(x.type),'nullable':x.nullable,'default':str(x.server_default.arg) if x.server_default else None} for x in t.c if x.name not in actual]
    if absent: missing[name]=absent
   return {'model_tables':len(Base.metadata.tables),'database_tables':len(tables),'missing_tables':sorted(set(Base.metadata.tables)-tables),'missing_columns':missing}
  result=await c.run_sync(compare)
 Path('scratch/master-schema-diff.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 print(json.dumps(result,indent=2))
 await e.dispose()
asyncio.run(main())
