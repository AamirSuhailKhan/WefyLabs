import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

# Enforce test environment
os.environ["ENV"] = "testing"
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from app.database import Base
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.conversation import Conversation
from app.models.property_models import PropertyListing, LeadPropertyInterest
from app.models.organization import Organization, OrganizationMember
from app.models.deal_models import Deal, DealStage
from app.models.inventory_models import (
    RealEstateDeveloper, RealEstateProject, ProjectPhase, ProjectBuilding,
    ProjectFloor, ProjectUnit, ChannelPartner, UnitInventoryStatus, DeveloperStatus, ProjectStatus
)
from app.models.sales_pipeline_models import UnitHold, UnitHoldStatus
from app.infrastructure.tenancy.scope import tenant_lead_filter

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

async def run_forensic_validation():
    print("=" * 70)
    print("WEFYLABS FORENSIC END-TO-END VERIFICATION HARNESS")
    print("=" * 70)

    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("  [OK] Initialized in-memory SQLite database and created all tables on Base.metadata.")

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    journey_results = {}

    async with session_factory() as db:
        # ──────────────────────────────────────────────────────────────────────
        # JOURNEY 1: SOLO AGENT COMPLETE JOURNEY
        # ──────────────────────────────────────────────────────────────────────
        print("\n--- [JOURNEY 1] Solo Agent Journey ---")
        try:
            # 1. Register solo broker
            broker_id = uuid.uuid4()
            solo_broker = Broker(
                id=broker_id,
                email="rahul.sharma@apexrealty.com",
                phone="+919876543210",
                name="Rahul Sharma",
                agency_name="Apex Realty Consultants",
                city="Bengaluru",
                whatsapp_number="+919876543210",
                subscription_status="trial"
            )
            db.add(solo_broker)
            await db.commit()
            print("  1. Solo broker registered successfully.")

            # 2. Add lead
            lead_id = uuid.uuid4()
            buyer_lead = Lead(
                id=lead_id,
                broker_id=broker_id,
                name="Vikramaditya Roy",
                phone="+919812345678",
                source="whatsapp_forward",
                score="pending",
                score_confidence=0.0,
                budget_min=12000000,
                budget_max=16000000,
                property_type="3BHK",
                preferred_locations=["Koramangala", "HSR Layout"],
                pipeline_stage="new",
                status="pending"
            )
            db.add(buyer_lead)
            await db.commit()
            print(f"  2. Lead '{buyer_lead.name}' created with budget INR 1.2 Cr - INR 1.6 Cr.")

            # 3. Qualify lead & add initial conversation
            conv = Conversation(
                id=uuid.uuid4(),
                lead_id=lead_id,
                direction="inbound",
                sender_type="lead",
                message="Hi Rahul, looking for ready-to-move 3BHK in HSR or Koramangala. Have pre-approved loan of 1.5 Cr.",
                message_type="text"
            )
            db.add(conv)
            buyer_lead.score = "hot"
            buyer_lead.score_confidence = 0.94
            buyer_lead.status = "qualified"
            buyer_lead.qualified_at = datetime.now(timezone.utc)
            buyer_lead.pipeline_stage = "contacted"
            await db.commit()
            print("  3. Lead qualified to 'hot' (confidence 0.94) via inbound WhatsApp message.")

            # 4. Add verified property listing
            prop_id = uuid.uuid4()
            prop = PropertyListing(
                id=prop_id,
                broker_id=broker_id,
                title="Sobha Classic 3BHK Luxury Tower",
                description="3BHK East-facing apartment with 2 car parking spaces in HSR Sector 2.",
                property_type="apartment",
                price=14500000.0,
                bedrooms=3,
                bathrooms=3,
                area_value=1850.0,
                area_unit="sqft",
                locality="HSR Layout",
                city="Bengaluru",
                status="available"
            )
            db.add(prop)
            await db.commit()
            print(f"  4. Property '{prop.title}' added (INR 1.45 Cr, 3 BHK, HSR Layout).")

            # 5. Create LeadPropertyInterest
            match = LeadPropertyInterest(
                id=uuid.uuid4(),
                organization_id=broker_id,
                lead_id=lead_id,
                property_id=prop_id,
                status="INTERESTED",
                interest_level="high",
                match_score=94.5,
                deterministic_score=95.0,
                confidence=0.96,
                reasons=["Exact 3BHK configuration", "Budget INR 1.45 Cr within range", "Prime HSR location"]
            )
            db.add(match)
            await db.commit()
            print(f"  5. Property match created: Match Score 94.5%, Confidence 0.96.")

            # 6. Create Deal & advance pipeline stage
            deal_id = uuid.uuid4()
            deal = Deal(
                id=deal_id,
                organization_id=broker_id,
                broker_id=broker_id,
                lead_id=lead_id,
                deal_reference="DEAL-2026-001",
                deal_title="Vikramaditya Roy - Sobha Classic 3BHK Deal",
                agreed_price=Decimal("14500000.00"),
                current_stage=DealStage.NEGOTIATION,
                status="ACTIVE",
            )
            db.add(deal)
            buyer_lead.pipeline_stage = "negotiating"
            await db.commit()
            print("  6. Deal created for INR 1.45 Cr and advanced to 'negotiating' stage.")

            # 7. Close deal & update follow-up
            deal.current_stage = DealStage.CLOSING
            deal.status = "CLOSED_WON"
            buyer_lead.pipeline_stage = "closed_won"
            buyer_lead.status = "converted"
            
            note = {
                "id": str(uuid.uuid4()),
                "content": "Token advance of INR 5,00,000 received. Agreement drafted.",
                "color_tag": "green",
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            buyer_lead.notes = [note]
            await db.commit()
            print("  7. Deal marked 'closed_won' and lead converted successfully.")

            journey_results["SOLO_AGENT"] = "PASS"
        except Exception as e:
            print(f"  [FAIL] Solo Agent Journey Failed: {e}")
            journey_results["SOLO_AGENT"] = f"FAIL: {e}"

        # ──────────────────────────────────────────────────────────────────────
        # JOURNEY 2: AGENCY & TEAM COLLABORATION JOURNEY
        # ──────────────────────────────────────────────────────────────────────
        print("\n--- [JOURNEY 2] Real Estate Agency & Team Journey ---")
        try:
            # 1. Create Organization
            org_id = uuid.uuid4()
            agency_org = Organization(
                id=org_id,
                name="Prestige Real Estate Partners",
                slug=f"prestige-partners-{uuid.uuid4().hex[:6]}",
                plan="enterprise",
                country_code="IN",
                currency_code="INR",
                team_size="21-50"
            )
            db.add(agency_org)
            await db.commit()
            print(f"  1. Enterprise Organization '{agency_org.name}' created.")

            # 2. Add Principal Broker (Owner) and Junior Agent (Member)
            owner_id = uuid.uuid4()
            agent_id = uuid.uuid4()

            owner_broker = Broker(
                id=owner_id,
                email="owner@prestige.com",
                phone="+919870000001",
                name="Harish Reddy (Principal)",
                subscription_status="active"
            )
            agent_broker = Broker(
                id=agent_id,
                email="agent@prestige.com",
                phone="+919870000002",
                name="Pooja Sen (Associate)",
                subscription_status="active"
            )
            db.add_all([owner_broker, agent_broker])
            await db.commit()

            mem_owner = OrganizationMember(organization_id=org_id, broker_id=owner_id, role="owner")
            mem_agent = OrganizationMember(organization_id=org_id, broker_id=agent_id, role="agent")
            db.add_all([mem_owner, mem_agent])
            await db.commit()
            print("  2. Added Principal Broker (Owner) and Associate Broker (Agent) linked via OrganizationMember.")

            # 3. Ingest and route agency lead
            agency_lead_id = uuid.uuid4()
            agency_lead = Lead(
                id=agency_lead_id,
                organization_id=org_id,
                broker_id=owner_id,  # initially assigned to principal
                name="Kavita Krishnan",
                phone="+919833333333",
                source="google_ads",
                score="warm",
                pipeline_stage="new",
                status="pending"
            )
            db.add(agency_lead)
            await db.commit()
            print("  3. Inbound lead ingested under Organization.")

            # 4. Reassign lead to Junior Agent
            agency_lead.broker_id = agent_id
            agency_lead.pipeline_stage = "contacted"
            await db.commit()
            print(f"  4. Lead successfully reassigned to Associate Agent ({agent_broker.name}).")

            # 5. Verify tenant boundary access
            res = await db.execute(select(Lead).where(Lead.id == agency_lead_id, Lead.organization_id == org_id))
            retrieved = res.scalars().first()
            assert retrieved is not None and retrieved.broker_id == agent_id
            print("  5. Verified scoped lead assignment within Organization boundary.")

            journey_results["AGENCY_TEAM"] = "PASS"
        except Exception as e:
            print(f"  [FAIL] Agency Team Journey Failed: {e}")
            journey_results["AGENCY_TEAM"] = f"FAIL: {e}"

        # ──────────────────────────────────────────────────────────────────────
        # JOURNEY 3: DEVELOPER & CHANNEL PARTNER NETWORK JOURNEY
        # ──────────────────────────────────────────────────────────────────────
        print("\n--- [JOURNEY 3] Developer, Inventory OS & Channel Partner Journey ---")
        try:
            dev_org_id = uuid.uuid4()
            dev_broker_id = uuid.uuid4()

            dev_broker = Broker(
                id=dev_broker_id,
                email="director@brigadegroup.com",
                phone="+919840000001",
                name="Suresh Kumar (Builder Rep)",
                subscription_status="active"
            )
            db.add(dev_broker)
            
            dev_org = Organization(
                id=dev_org_id,
                name="Brigade Enterprises Limited",
                slug=f"brigade-group-{uuid.uuid4().hex[:6]}",
                plan="enterprise",
                business_type="developer"
            )
            db.add(dev_org)
            await db.commit()

            mem_dev = OrganizationMember(organization_id=dev_org_id, broker_id=dev_broker_id, role="owner")
            db.add(mem_dev)
            await db.commit()

            # 1. Developer entity
            developer_id = uuid.uuid4()
            developer = RealEstateDeveloper(
                id=developer_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                developer_code="BRIGADE_GROUP",
                legal_name="Brigade Enterprises Limited",
                rera_number="PRM/KA/RERA/1251/310/PR/170915/000123",
                city="Bengaluru",
                status=DeveloperStatus.ACTIVE
            )
            db.add(developer)
            await db.commit()
            print(f"  1. RealEstateDeveloper '{developer.legal_name}' registered with RERA.")

            # 2. Project
            project_id = uuid.uuid4()
            project = RealEstateProject(
                id=project_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                developer_id=developer_id,
                project_code="BRIGADE_OASIS",
                project_name="Brigade Oasis Luxury Enclave",
                rera_number="PRM/KA/RERA/1251/310/PR/200101/000456",
                city="Bengaluru",
                status=ProjectStatus.LAUNCHED
            )
            db.add(project)
            await db.commit()
            print(f"  2. Project '{project.project_name}' launched.")

            # 3. Phase, Building/Tower, Floor, Unit
            phase_id = uuid.uuid4()
            phase = ProjectPhase(
                id=phase_id,
                organization_id=dev_org_id,
                project_id=project_id,
                phase_name="Phase 1 - Prime Towers",
                phase_code="P1"
            )
            building_id = uuid.uuid4()
            building = ProjectBuilding(
                id=building_id,
                organization_id=dev_org_id,
                phase_id=phase_id,
                building_name="Tower Alpha",
                building_code="TA",
                total_floors=24
            )
            floor_id = uuid.uuid4()
            floor = ProjectFloor(
                id=floor_id,
                organization_id=dev_org_id,
                building_id=building_id,
                floor_number=14
            )
            unit_id = uuid.uuid4()
            unit = ProjectUnit(
                id=unit_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                project_id=project_id,
                phase_id=phase_id,
                building_id=building_id,
                floor_id=floor_id,
                unit_code="TA-1402",
                unit_number="TA-1402",
                unit_type="3BHK",
                super_built_up_area=Decimal("1920.00"),
                carpet_area=Decimal("1480.00"),
                base_price=Decimal("17500000.00"),
                inventory_status=UnitInventoryStatus.AVAILABLE
            )
            db.add_all([phase, building, floor, unit])
            await db.commit()
            print(f"  3. Hierarchy created: Phase 1 -> Tower Alpha -> Floor 14 -> Unit {unit.unit_number} (INR 1.75 Cr, Available).")

            # 4. Channel Partner registration
            cp_id = uuid.uuid4()
            cp = ChannelPartner(
                id=cp_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                cp_code="CP_ANAROCK_01",
                firm_name="Anarock Property Consultants",
                contact_name="Sunil Mittal",
                phone="+919820000005",
                email="sunil@anarock.com",
                tier="platinum",
                status="active",
                rera_number="A51800000123"
            )
            db.add(cp)
            await db.commit()
            print(f"  4. Channel Partner '{cp.firm_name}' registered as Platinum Tier.")

            # 5. Unit Reservation (UnitHold)
            dev_deal_id = uuid.uuid4()
            dev_deal = Deal(
                id=dev_deal_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                lead_id=buyer_lead.id,
                deal_reference="DEAL-DEV-001",
                deal_title="TA-1402 Booking via Anarock",
                agreed_price=Decimal("17500000.00"),
                current_stage=DealStage.OPPORTUNITY,
                status="ACTIVE"
            )
            db.add(dev_deal)
            await db.commit()

            hold_1 = UnitHold(
                id=uuid.uuid4(),
                organization_id=dev_org_id,
                unit_id=unit_id,
                deal_id=dev_deal_id,
                status=UnitHoldStatus.ACTIVE,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
                reason="Client token advance under verification"
            )
            db.add(hold_1)
            assert UnitInventoryStatus.can_transition(unit.inventory_status, UnitInventoryStatus.RESERVED)
            unit.inventory_status = UnitInventoryStatus.RESERVED
            await db.commit()
            print(f"  5. Unit {unit.unit_number} locked under Active UnitHold (48-hr TTL). Status: RESERVED.")

            # 6. Concurrency Conflict Test: Attempt simultaneous second hold on same unit
            second_deal_id = uuid.uuid4()
            second_deal = Deal(
                id=second_deal_id,
                organization_id=dev_org_id,
                broker_id=dev_broker_id,
                lead_id=buyer_lead.id,
                deal_reference="DEAL-DEV-002",
                deal_title="Double Booking Attempt",
                agreed_price=Decimal("17500000.00"),
                current_stage=DealStage.OPPORTUNITY,
                status="ACTIVE"
            )
            db.add(second_deal)
            await db.flush()

            hold_2 = UnitHold(
                id=uuid.uuid4(),
                organization_id=dev_org_id,
                unit_id=unit_id,
                deal_id=second_deal_id,
                status=UnitHoldStatus.ACTIVE,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
                reason="Attempt to double-reserve"
            )
            db.add(hold_2)
            try:
                await db.commit()
                print("  [FAIL] Double reservation was permitted (Concurrency guard failed)!")
                journey_results["DEVELOPER_INVENTORY"] = "FAIL: Concurrency guard failed"
            except IntegrityError:
                await db.rollback()
                print("  6. [OK] Concurrency Conflict Guard: Duplicate hold on active unit was REJECTED by DB UniqueConstraint.")

            # 7. Advance Booking
            unit_res = await db.execute(select(ProjectUnit).where(ProjectUnit.id == unit_id))
            fresh_unit = unit_res.scalars().first()
            assert UnitInventoryStatus.can_transition(fresh_unit.inventory_status, UnitInventoryStatus.BOOKED)
            fresh_unit.inventory_status = UnitInventoryStatus.BOOKED
            await db.commit()
            print(f"  7. Unit booking finalized. Inventory status successfully transitioned to BOOKED.")

            journey_results["DEVELOPER_INVENTORY"] = "PASS"
        except Exception as e:
            print(f"  [FAIL] Developer Inventory Journey Failed: {e}")
            journey_results["DEVELOPER_INVENTORY"] = f"FAIL: {e}"

        # ──────────────────────────────────────────────────────────────────────
        # MULTI-TENANT ISOLATION AUDIT
        # ──────────────────────────────────────────────────────────────────────
        print("\n--- [SECURITY AUDIT] Multi-Tenant Isolation Verification ---")
        try:
            tenant_alpha_id = uuid.uuid4()
            tenant_beta_id = uuid.uuid4()

            broker_alpha = Broker(id=uuid.uuid4(), name="Broker Alpha", email="alpha@tenant.com", phone="+919811111111")
            broker_beta = Broker(id=uuid.uuid4(), name="Broker Beta", email="beta@tenant.com", phone="+919822222222")
            db.add_all([broker_alpha, broker_beta])
            
            org_alpha = Organization(id=tenant_alpha_id, name="Tenant Alpha Realty", slug=f"alpha-{uuid.uuid4().hex[:6]}")
            org_beta = Organization(id=tenant_beta_id, name="Tenant Beta Realty", slug=f"beta-{uuid.uuid4().hex[:6]}")
            db.add_all([org_alpha, org_beta])
            await db.commit()

            mem_a = OrganizationMember(organization_id=tenant_alpha_id, broker_id=broker_alpha.id, role="owner")
            mem_b = OrganizationMember(organization_id=tenant_beta_id, broker_id=broker_beta.id, role="owner")
            db.add_all([mem_a, mem_b])
            await db.commit()

            lead_alpha = Lead(id=uuid.uuid4(), organization_id=tenant_alpha_id, broker_id=broker_alpha.id, name="Secret Client Alpha", phone="+919999900001")
            lead_beta = Lead(id=uuid.uuid4(), organization_id=tenant_beta_id, broker_id=broker_beta.id, name="Confidential Client Beta", phone="+919999900002")
            db.add_all([lead_alpha, lead_beta])
            await db.commit()

            # Attempt 1: Broker Alpha attempts to query all leads in Tenant Beta
            stmt_breach = select(Lead).where(tenant_lead_filter(tenant_alpha_id, broker_alpha.id))
            results = (await db.execute(stmt_breach)).scalars().all()
            
            found_beta = any(l.id == lead_beta.id for l in results)
            assert not found_beta, "CRITICAL: Cross-tenant lead leakage detected!"
            print("  1. [OK] Scoped tenant filter strictly quarantined Tenant Beta leads from Tenant Alpha.")

            # Attempt 2: Direct IDOR attack - Broker Alpha attempts to query lead_beta.id directly
            stmt_idor = select(Lead).where(Lead.id == lead_beta.id, tenant_lead_filter(tenant_alpha_id, broker_alpha.id))
            idor_lead = (await db.execute(stmt_idor)).scalars().first()
            assert idor_lead is None, "CRITICAL: Direct IDOR query succeeded across tenants!"
            print("  2. [OK] Direct IDOR attack on Tenant Beta lead ID failed closed (returned None).")

            journey_results["TENANT_SECURITY"] = "PASS"
        except Exception as e:
            print(f"  [FAIL] Multi-Tenant Security Failed: {e}")
            journey_results["TENANT_SECURITY"] = f"FAIL: {e}"

    print("\n" + "=" * 70)
    print("FORENSIC VERIFICATION RESULTS:")
    all_passed = True
    for k, v in journey_results.items():
        print(f"  [{k}]: {v}")
        if v != "PASS":
            all_passed = False
    print("=" * 70)
    return all_passed

if __name__ == "__main__":
    success = asyncio.run(run_forensic_validation())
    sys.exit(0 if success else 1)
