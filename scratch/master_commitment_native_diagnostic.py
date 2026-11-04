"""Actual promise workflow in a disposable PostgreSQL transaction; no commit."""
import asyncio
import json
import uuid
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from app.config import settings
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization
from app.modules.follow_up.commitment_service import CommitmentService
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession,create_async_engine
from sqlalchemy.pool import NullPool


async def main():
    target=make_url(settings.DATABASE_URL)
    assert target.host=='wefylabs-master-postgres' and target.port==5432 and target.database=='wefylabs_master_test'
    engine=create_async_engine(settings.DATABASE_URL,poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            transaction=await connection.begin()
            try:
                async with AsyncSession(connection,expire_on_commit=False,join_transaction_mode='create_savepoint') as db:
                    org=Organization(name='Synthetic rollback commitment tenant',slug='commitment-diagnostic-'+uuid.uuid4().hex)
                    broker=Broker(name='Synthetic promise owner',email=uuid.uuid4().hex+'@example.com')
                    db.add_all([org,broker]);await db.flush()
                    lead=Lead(broker_id=broker.id,organization_id=org.id,name='Synthetic promise lead',phone='+971501234570',status='active')
                    db.add(lead);await db.flush()
                    try:
                        row=await CommitmentService(db).record_customer_commitment(str(org.id),str(lead.id),str(broker.id),
                            'Synthetic promise with explicit deadline',due_at=datetime.now(timezone.utc)+timedelta(days=2))
                        proof={'workflow_succeeded':True,'commitment_id':row.id,'rolled_back':True}
                    except Exception as exc:
                        original=getattr(exc,'orig',exc)
                        proof={'workflow_succeeded':False,'error_type':type(exc).__name__,
                            'database_code':getattr(original,'sqlstate',None),'error':str(original)[:500],'rolled_back':True}
            finally:
                await transaction.rollback()
        Path(sys.argv[1] if len(sys.argv)>1 else '/verification/master-commitment-current-diagnostic.json').write_text(json.dumps(proof,indent=2))
        print(json.dumps(proof))
    finally:
        await engine.dispose()


asyncio.run(main())
