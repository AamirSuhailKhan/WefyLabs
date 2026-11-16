"""Durable budget transactions must never commit a caller's business session."""
from sqlalchemy.ext.asyncio import AsyncConnection,async_sessionmaker

from app.modules.billing.services.entitlement_service import EntitlementService


class BudgetTransactions:
    def __init__(self,request_db,organization_id):
        bound=request_db.bind
        engine=bound.engine if isinstance(bound,AsyncConnection) else bound
        if engine is None or engine.dialect.name!='postgresql':
            raise ValueError('Durable operation budgets require PostgreSQL')
        self.organization_id=organization_id
        self.factory=async_sessionmaker(engine,expire_on_commit=False,autoflush=False)

    async def reserve(self,key,quantity,*,action_reference,request_fingerprint):
        async with self.factory() as db:
            return await EntitlementService(db).reserve_entitlement(self.organization_id,key,quantity,
                action_reference=action_reference,request_fingerprint=request_fingerprint,ttl_seconds=300)

    async def claim(self,reservation_id):
        async with self.factory() as db:
            return await EntitlementService(db).claim_reservation(self.organization_id,reservation_id)

    async def settle(self,reservation_id,quantity):
        async with self.factory() as db:
            return await EntitlementService(db).commit_reservation(self.organization_id,reservation_id,actual_quantity=quantity)

    async def release(self,reservation_id,reason):
        async with self.factory() as db:
            return await EntitlementService(db).release_reservation(self.organization_id,reservation_id,reason=reason)

    async def unknown(self,reservation_id,reason):
        async with self.factory() as db:
            return await EntitlementService(db).mark_reservation_unknown(self.organization_id,reservation_id,reason=reason)
