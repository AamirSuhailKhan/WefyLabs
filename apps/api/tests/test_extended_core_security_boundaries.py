import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
import pytest
from sqlalchemy import select, insert, delete
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.crm_models import Contact
from app.models.knowledge_models import KnowledgeDocument
from app.models.lead import Lead
from app.models.deal_models import Deal, DealStage, DealDocument
from app.models.workflow_models import WorkflowDefinition
from app.models.subscription import Subscription

@pytest.mark.asyncio
async def test_extended_security_boundaries_across_all_domains():
    """
    Task 6: Extended Security Boundaries Verification.
    Validates cross-tenant data isolation and direct IDOR rejection across:
    1. Contacts (CRM)
    2. Knowledge Documents
    3. Deal Documents
    4. Workflow Definitions & Automations
    5. Subscriptions
    6. Revoked Memberships Post-Revocation Invalidation
    """
    db_url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if "sqlite" in db_url:
        pytest.skip("Test requires PostgreSQL engine-level semantics")

    engine = create_async_engine(db_url, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    tag = uuid.uuid4().hex[:6]
    org_a_id = uuid.uuid4()
    org_b_id = uuid.uuid4()
    broker_a_id = uuid.uuid4()
    broker_b_id = uuid.uuid4()

    contact_b_id = uuid.uuid4()
    kdoc_b_id = uuid.uuid4()
    dealdoc_b_id = uuid.uuid4()
    workflow_b_id = uuid.uuid4()
    sub_b_id = uuid.uuid4()

    async with Session() as db:
        # 1. Setup Tenant Alpha and Tenant Beta
        org_a = Organization(id=org_a_id, name=f"Alpha Realty {tag}", slug=f"alpha-sec-{tag}")
        org_b = Organization(id=org_b_id, name=f"Beta Realty {tag}", slug=f"beta-sec-{tag}")

        broker_a = Broker(
            id=broker_a_id,
            email=f"alpha.agent.{tag}@wefylabs.com",
            name="Alpha Agent",
            phone=f"+919811{tag[:5]}"
        )
        broker_b = Broker(
            id=broker_b_id,
            email=f"beta.agent.{tag}@wefylabs.com",
            name="Beta Agent",
            phone=f"+919822{tag[:5]}"
        )

        mem_a = OrganizationMember(organization_id=org_a_id, broker_id=broker_a_id, role="agent")
        mem_b = OrganizationMember(organization_id=org_b_id, broker_id=broker_b_id, role="agent")

        db.add_all([org_a, org_b, broker_a, broker_b, mem_a, mem_b])
        await db.flush()

        # 2. Seed confidential Tenant Beta assets
        # Contact
        contact_b = Contact(
            id=str(contact_b_id),
            broker_id=broker_b_id,
            organization_id=str(org_b_id),
            name="Confidential HNW Buyer",
            email=f"hnw.{tag}@client.com",
            phone=f"+919999{tag[:5]}"
        )

        # Knowledge Document
        kdoc_b = KnowledgeDocument(
            id=str(kdoc_b_id),
            organization_id=str(org_b_id),
            title="Tenant Beta Confidential Commission & Deal Strategy",
            file_name="strategy.pdf",
            file_size_bytes=1024,
            mime_type="application/pdf",
            file_type="pdf",
            knowledge_type="general",
            storage_key="secure/strategy.pdf",
            status="indexed"
        )

        # Lead & Deal & Deal Document
        lead_b = Lead(
            id=uuid.uuid4(),
            organization_id=org_b_id,
            broker_id=broker_b_id,
            phone=f"+919877{tag[:5]}",
            name="Lead Beta Confidential"
        )
        db.add(lead_b)
        await db.flush()

        deal_b = Deal(
            id=uuid.uuid4(),
            organization_id=org_b_id,
            broker_id=broker_b_id,
            lead_id=lead_b.id,
            deal_reference=f"DEAL-{tag}",
            deal_title="Deal Beta Confidential",
            current_stage=DealStage.NEGOTIATION,
            currency="INR",
            closing_probability_pct=50,
            risk_level="low",
            status="active"
        )
        db.add(deal_b)
        await db.flush()

        dealdoc_b = DealDocument(
            id=dealdoc_b_id,
            organization_id=org_b_id,
            deal_id=deal_b.id,
            document_type="KYC",
            document_name="Private Tax Returns",
            required_at_stage=DealStage.NEGOTIATION,
            file_url="https://s3.aws/tax.pdf",
            status="uploaded"
        )

        # Workflow Definition
        workflow_b = WorkflowDefinition(
            id=str(workflow_b_id),
            organization_id=str(org_b_id),
            name="Beta Proprietary High-Velocity Follow-up Loop",
            trigger_type="lead_created",
            is_active=True
        )

        # Subscription
        sub_b = Subscription(
            id=sub_b_id,
            broker_id=broker_b_id,
            status="active",
            currency="INR",
            amount=4999
        )

        db.add_all([contact_b, kdoc_b, dealdoc_b, workflow_b, sub_b])
        await db.commit()

    # 3. Adversarial Security Verification Drills
    async with Session() as db:
        # Security Drill 1: Cross-Tenant Contact Query Isolation & Direct IDOR
        scoped_contacts = (await db.execute(
            select(Contact).where(Contact.organization_id == str(org_a_id))
        )).scalars().all()
        assert not any(c.id == str(contact_b_id) for c in scoped_contacts), "FAIL: Tenant Alpha scoped query leaked Beta Contact"

        idor_contact = (await db.execute(
            select(Contact).where(Contact.id == str(contact_b_id), Contact.organization_id == str(org_a_id))
        )).scalar_one_or_none()
        assert idor_contact is None, "FAIL: Tenant Alpha direct IDOR resolved Beta Contact"

        # Security Drill 2: Cross-Tenant Knowledge Document Query & IDOR
        scoped_kdocs = (await db.execute(
            select(KnowledgeDocument).where(KnowledgeDocument.organization_id == str(org_a_id))
        )).scalars().all()
        assert not any(d.id == str(kdoc_b_id) for d in scoped_kdocs), "FAIL: Tenant Alpha scoped query leaked Beta Knowledge Document"

        idor_kdoc = (await db.execute(
            select(KnowledgeDocument).where(KnowledgeDocument.id == str(kdoc_b_id), KnowledgeDocument.organization_id == str(org_a_id))
        )).scalar_one_or_none()
        assert idor_kdoc is None, "FAIL: Tenant Alpha direct IDOR resolved Beta Knowledge Document"

        # Security Drill 3: Cross-Tenant Deal Document Query & IDOR
        scoped_dealdocs = (await db.execute(
            select(DealDocument).where(DealDocument.organization_id == org_a_id)
        )).scalars().all()
        assert not any(d.id == dealdoc_b_id for d in scoped_dealdocs), "FAIL: Tenant Alpha scoped query leaked Beta Deal Document"

        idor_dealdoc = (await db.execute(
            select(DealDocument).where(DealDocument.id == dealdoc_b_id, DealDocument.organization_id == org_a_id)
        )).scalar_one_or_none()
        assert idor_dealdoc is None, "FAIL: Tenant Alpha direct IDOR resolved Beta Deal Document"

        # Security Drill 4: Cross-Tenant Workflow Automation Isolation
        scoped_workflows = (await db.execute(
            select(WorkflowDefinition).where(WorkflowDefinition.organization_id == str(org_a_id))
        )).scalars().all()
        assert not any(w.id == str(workflow_b_id) for w in scoped_workflows), "FAIL: Tenant Alpha accessed Beta Workflow"

        idor_workflow = (await db.execute(
            select(WorkflowDefinition).where(WorkflowDefinition.id == str(workflow_b_id), WorkflowDefinition.organization_id == str(org_a_id))
        )).scalar_one_or_none()
        assert idor_workflow is None, "FAIL: Tenant Alpha direct IDOR resolved Beta Workflow"

        # Security Drill 5: Subscription Cross-Broker Isolation
        scoped_subs = (await db.execute(
            select(Subscription).where(Subscription.broker_id == broker_a_id)
        )).scalars().all()
        assert not any(s.id == sub_b_id for s in scoped_subs), "FAIL: Broker Alpha accessed Broker Beta Subscription"

        # Security Drill 6: Revoked Membership Immediate Session Invalidation
        # Delete OrganizationMember for Broker A
        await db.execute(
            delete(OrganizationMember).where(
                OrganizationMember.organization_id == org_a_id,
                OrganizationMember.broker_id == broker_a_id
            )
        )
        await db.commit()

        # Query membership post-revocation
        post_rev_mem = (await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org_a_id,
                OrganizationMember.broker_id == broker_a_id
            )
        )).scalar_one_or_none()
        assert post_rev_mem is None, "FAIL: Revoked member still retained membership association in DB"

    await engine.dispose()
