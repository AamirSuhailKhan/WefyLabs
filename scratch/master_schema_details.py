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
  def details(conn):
   i=inspect(conn); cols=i.get_multi_columns(); missing=json.loads(Path('scratch/master-schema-diff.json').read_text())['missing_columns']; out={}
   for name in missing:
    actual=cols[(None,name)]; t=Base.metadata.tables[name]
    extras=[x['name'] for x in actual if x['name'] not in t.c]
    additions=[{'name':x.name,'nullable':x.nullable,'python_default':str(x.default.arg) if x.default else None} for x in t.c if x.name not in {r['name'] for r in actual}]
    out[name]={'legacy_columns':extras,'missing':additions}
   return out
  r=await c.run_sync(details)
 Path('scratch/master-schema-details.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
 print(json.dumps(r,indent=2))
 await e.dispose()
asyncio.run(main())
