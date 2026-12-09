"""Regression reproduction: a valid maximum cohort date must not overflow."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import install_guard


async def check():
    sys.path[:0]=[str(ROOT/'apps/api'),str(ROOT/'tests/audit')]
    from v6_fixtures import TenantFixture
    fixture=TenantFixture(transactional=False,separate_organizations=True)
    await fixture.setup()
    try:
        response=await fixture.client.get('/api/v1/recovery/results',params={'start':'9999-12-31','end':'9999-12-31'})
        print('Authorized results maximum-date status:',response.status_code)
        assert response.status_code==200, 'A valid inclusive maximum date must not cause an internal server error'
    finally:
        await fixture.teardown()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='wefylabs-audit-date-') as folder:
        empty=Path(folder)/'empty.env';empty.write_text('',encoding='utf-8')
        os.environ['ENV_FILE']=str(empty)
        install_guard()
        asyncio.run(check())
