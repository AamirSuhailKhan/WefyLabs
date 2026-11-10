"""Numeric UUID hex must not acquire SQLite numeric affinity and lose identity."""
import uuid

import pytest
from sqlalchemy import select,text
from sqlalchemy.dialects import postgresql
from app.models.lead import Lead


@pytest.mark.parametrize('hex_value',['11111111111141118111111111111110','00000000000040008000000000000001'])
async def test_numeric_uuid_roundtrip_preserves_identity(db_session,test_broker,hex_value):
    identity=uuid.UUID(hex_value)
    db_session.add(Lead(id=identity,broker_id=test_broker.id,phone='+19995550911'))
    await db_session.commit();db_session.expire_all()
    row=await db_session.scalar(select(Lead).where(Lead.id==identity))
    assert row is not None and row.id==identity
    stored=await db_session.execute(text('SELECT typeof(id),id FROM leads WHERE phone=:phone'),{'phone':'+19995550911'})
    kind,value=stored.one()
    assert kind=='text' and value==hex_value


async def test_adjacent_numeric_uuids_remain_distinct(db_session,test_broker):
    values=[uuid.UUID('11111111111141118111111111111110'),uuid.UUID('11111111111141118111111111111111')]
    db_session.add_all([Lead(id=value,broker_id=test_broker.id,phone='+1999555091'+str(i+2)) for i,value in enumerate(values)])
    await db_session.commit();db_session.expire_all()
    rows=(await db_session.scalars(select(Lead).where(Lead.id.in_(values)))).all()
    assert {row.id for row in rows}==set(values)


def test_postgres_uuid_ddl_remains_native():
    assert str(Lead.__table__.c.id.type.compile(dialect=postgresql.dialect()))=='UUID'
