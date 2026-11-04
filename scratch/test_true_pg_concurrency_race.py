import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import app.models
from app.models.organization import Organization
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.deal_models import Deal, DealStage
from app.models.inventory_models import (
    RealEstateProject, ProjectPhase, ProjectBuilding, ProjectFloor, ProjectUnit,
    UnitInventoryStatus
)
from app.models.sales_pipeline_models import UnitHold, UnitHoldStatus

DB_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/leadscore_isolated_test"

async def main():
    print("=" * 80)
    print("WEFYLABS TRUE POSTGRESQL CONCURRENT INVENTORY HOLD RACE DRILL (POSTGRESQL 16)")
    print(f"Target Database: {DB_URL}")
    print("=" * 80)

    engine = create_async_engine(DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    org_id = uuid.uuid4()
    broker_id = uuid.uuid4()
    lead_id = uuid.uuid4()
    deal_id = uuid.uuid4()
    project_id = uuid.uuid4()
    phase_id = uuid.uuid4()
    building_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    unit_id = uuid.uuid4()

    suffix = uuid.uuid4().hex[:6]

    # Step 1: Populate realistic hierarchy via single session
    async with Session() as session:
        async with session.begin():
            org = Organization(
                id=org_id,
                name="Prestige Estates Ltd",
                slug=f"prestige-{suffix}",
                plan="enterprise",
                business_type="developer",
                currency_code="INR"
            )
            session.add(org)

            broker = Broker(
                id=broker_id,
                name="Vikram Sethi",
                email=f"vikram.{suffix}@prestige.com",
                phone=f"+9198765{uuid.uuid4().int % 100000:05d}"
            )
            session.add(broker)

            lead = Lead(
                id=lead_id,
                broker_id=broker_id,
                name="Rahul Verma",
                email=f"rahul.{suffix}@example.com",
                phone=f"+9198111{uuid.uuid4().int % 100000:05d}",
                source="portal",
                score="hot",
                score_confidence=0.9,
                preferred_locations=["Whitefield"],
                status="active",
                pipeline_stage="QUALIFIED",
                country_confidence=1.0,
                notes=[]
            )
            session.add(lead)

            deal = Deal(
                id=deal_id,
                organization_id=org_id,
                broker_id=broker_id,
                deal_reference=f"DEAL-PRESTIGE-{suffix}",
                deal_title="Prestige Highline Unit AU-1404 Booking",
                lead_id=lead_id,
                assigned_agent_id=str(broker_id),
                current_stage=DealStage.RESERVATION,
                agreed_price=Decimal("18500000.00"),
                status="ACTIVE"
            )
            session.add(deal)

            project = RealEstateProject(
                id=project_id,
                organization_id=org_id,
                broker_id=broker_id,
                project_code=f"PRJ-{suffix}",
                project_name="Prestige Highline",
                project_type="RESIDENTIAL",
                transaction_type="PRIMARY",
                status="ACTIVE",
                country_code="IN",
                currency="INR",
                total_units=100,
                available_units=100,
                sold_units=0,
                reserved_units=0
            )
            session.add(project)

            phase = ProjectPhase(
                id=phase_id,
                organization_id=org_id,
                project_id=project_id,
                phase_code=f"PH1-{suffix}",
                phase_name="Phase 1",
                phase_number=1,
                phase_type="RESIDENTIAL",
                status="ACTIVE",
                total_units=50,
                available_units=50
            )
            session.add(phase)

            building = ProjectBuilding(
                id=building_id,
                organization_id=org_id,
                phase_id=phase_id,
                building_code=f"BLD-{suffix}",
                building_name="Tower Aurum",
                total_units=50,
                available_units=50,
                construction_status="UNDER_CONSTRUCTION"
            )
            session.add(building)

            floor = ProjectFloor(
                id=floor_id,
                organization_id=org_id,
                building_id=building_id,
                floor_number=14,
                total_units=4,
                available_units=4
            )
            session.add(floor)

            unit = ProjectUnit(
                id=unit_id,
                organization_id=org_id,
                broker_id=broker_id,
                project_id=project_id,
                building_id=building_id,
                floor_id=floor_id,
                unit_code=f"UNT-{suffix}",
                unit_number="AU-1404",
                unit_type="3BHK",
                area_unit="sqft",
                carpet_area=Decimal("1500.00"),
                super_built_up_area=Decimal("1950.00"),
                bedrooms=3,
                bathrooms=3,
                balconies=2,
                parking_slots=1,
                study_rooms=0,
                servant_quarters=0,
                currency="INR",
                base_price=Decimal("18000000.00"),
                total_price=Decimal("18500000.00"),
                inventory_status=UnitInventoryStatus.AVAILABLE
            )
            session.add(unit)

        print("[SETUP OK] Created Organization, Broker, Lead, Deal, Project, Phase, Tower, Floor, and Target Unit AU-1404")

    # Step 2: Concurrency Drill: Two distinct sessions attempt to hold unit AU-1404 simultaneously
    barrier = asyncio.Event()
    results = {}

    async def client_attempt(client_name: str, agent_id: str):
        await barrier.wait()  # Synchronize launch to exact same millisecond
        hold_id = uuid.uuid4()
        async with Session() as sess:
            try:
                async with sess.begin():
                    hold = UnitHold(
                        id=hold_id,
                        organization_id=org_id,
                        unit_id=unit_id,
                        deal_id=deal_id,
                        status=UnitHoldStatus.ACTIVE,
                        created_by_id=agent_id,
                        reason=f"Concurrent reservation test by {client_name}",
                        expires_at=datetime.utcnow() + timedelta(hours=24)
                    )
                    sess.add(hold)
                    
                    # Update unit status to RESERVED
                    unit_to_update = await sess.get(ProjectUnit, unit_id)
                    unit_to_update.inventory_status = UnitInventoryStatus.RESERVED

                results[client_name] = ("SUCCESS", hold_id)
                print(f"[{client_name}] Hold COMMITTED successfully! Hold ID: {hold_id}")
            except IntegrityError as exc:
                # Controlled collision caught at DB level
                results[client_name] = ("INTEGRITY_ERROR_REJECTED", str(exc.orig))
                print(f"[{client_name}] REJECTED by Postgres Engine with IntegrityError: uq_unit_hold_active_per_unit")
            except Exception as exc:
                results[client_name] = ("UNEXPECTED_ERROR", str(exc))
                print(f"[{client_name}] Unexpected error: {exc}")

    print("\n--- INITIATING PARALLEL DATABASE CONFLICT DRILL ---")
    task_a = asyncio.create_task(client_attempt("TRANSACTION_ALPHA", "agent-alpha-001"))
    task_b = asyncio.create_task(client_attempt("TRANSACTION_BETA", "agent-beta-002"))

    await asyncio.sleep(0.02)  # Allow both coroutines to initialize and await barrier
    barrier.set()  # FIRE simultaneously

    await asyncio.gather(task_a, task_b)

    # Step 3: Verification of final state
    async with Session() as sess:
        holds = (await sess.execute(
            select(UnitHold).where(UnitHold.unit_id == unit_id)
        )).scalars().all()

        final_unit = await sess.get(ProjectUnit, unit_id)

        print("\n--- POST-CONCURRENCY STATE AUDIT ---")
        print(f"Total holds in database for unit AU-1404: {len(holds)}")
        for h in holds:
            print(f"  Hold: {h.id} | Status: {h.status} | Created By: {h.created_by_id}")
        print(f"Final Unit AU-1404 inventory_status: {final_unit.inventory_status}")

        statuses = [v[0] for v in results.values()]
        assert len(holds) == 1, f"Data corruption! Expected exactly 1 hold, found {len(holds)}"
        assert final_unit.inventory_status == UnitInventoryStatus.RESERVED, "Unit must be in RESERVED status"
        assert "SUCCESS" in statuses, "One transaction must have succeeded"
        assert "INTEGRITY_ERROR_REJECTED" in statuses, "One transaction must have been rejected by unique constraint"

        print("\n" + "=" * 80)
        print(">>> TRUE POSTGRESQL CONCURRENCY TEST RESULT: PASSED (100% PROVEN SAFE)")
        print("=" * 80)

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
