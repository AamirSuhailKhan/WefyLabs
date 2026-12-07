"""Real local rows + mounted HTTP + real synthetic JWT; no auth mocks or providers."""
import hashlib
import hmac
import os
import unittest
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

if os.environ.get("ENV") != "testing" or os.environ.get("DATABASE_URL") != "sqlite+aiosqlite:///:memory:":
    raise RuntimeError("Use the isolated v5_run_tests.py audit runner")

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.broker import Broker
from app.models.follow_up_models import CommunicationConsent
from app.models.inventory_models import (
    PriceBookEntry,
    ProjectPriceBook,
    RealEstateProject,
)
from app.models.organization import Organization
from app.models.property_models import PropertyListing
from app.modules.communication.canonical_service import verify_meta_hmac_signature
from app.modules.sales_action.guards.consent_guard import ConsentGuard
from app.modules.sales_action.taxonomies import CommunicationChannel


class ActualTenantBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.a, self.b = uuid.uuid4(), uuid.uuid4()
        self.project_b, self.book_b = uuid.uuid4(), uuid.uuid4()
        self.properties = [uuid.uuid4(), uuid.uuid4()]
        self.db.add_all([Organization(id=self.a, name="Synthetic A", slug=f"a-{self.a}"),
                         Organization(id=self.b, name="Synthetic B", slug=f"b-{self.b}"),
                         Broker(id=self.a, name="Synthetic A", email="a@example.invalid"),
                         Broker(id=self.b, name="Synthetic B", email="b@example.invalid")])
        await self.db.flush()
        self.db.add(RealEstateProject(id=self.project_b, organization_id=self.b, broker_id=self.b,
                                     project_code="PRIVATE-B", project_name="Synthetic B private project"))
        self.db.add(ProjectPriceBook(id=self.book_b, organization_id=self.b, project_id=self.project_b,
                                     version=1, title="Synthetic B private prices", effective_from=date.today()))
        for prop_id in self.properties:
            self.db.add(PropertyListing(id=prop_id, organization_id=self.b, broker_id=self.b, title="Synthetic B private listing",
                                        description="Synthetic confidential listing", price=100, area_value=800, currency_code="INR"))
        await self.db.commit()

        async def local_db():
            yield self.db

        app.dependency_overrides[get_db] = local_db
        # Real token signature/expiry/broker lookup path, with synthetic test settings.
        now = datetime.now(UTC)
        token = jwt.encode({"sub": str(self.a), "iat": now, "exp": now + timedelta(minutes=5), "auth_version": 0},
                           settings.SUPABASE_JWT_SECRET, algorithm="HS256")
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://audit.local",
                                        headers={"Authorization": f"Bearer {token}"})

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        await self.client.aclose()
        await self.db.close()
        await self.engine.dispose()

    async def test_authenticated_a_cannot_read_b_inventory_project(self):
        response = await self.client.get(f"/api/v1/inventory/projects/{self.project_b}")
        self.assertEqual(response.status_code, 404, response.text)

    async def test_reproduces_authenticated_a_reading_b_property_comparison(self):
        response = await self.client.post("/api/v1/recommendations/compare",
                                          json={"lead_id": str(uuid.uuid4()), "property_ids": list(map(str, self.properties))})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["compared_count"], 2)
        self.assertEqual({x["property_id"] for x in data["properties"]}, set(map(str, self.properties)))
        self.assertTrue(all(x["title"] == "Synthetic B private listing" for x in data["properties"]))

    async def test_reproduces_authenticated_a_writing_b_price_book_entry(self):
        response = await self.client.post(f"/api/v1/inventory/price-books/{self.book_b}/entries",
                                          json={"base_price": "12345.00", "unit_type": "Synthetic unauthorized entry"})
        self.assertEqual(response.status_code, 201, response.text)
        entry = (await self.db.execute(select(PriceBookEntry).where(PriceBookEntry.price_book_id == self.book_b))).scalars().one()
        self.assertEqual(str(entry.id), response.json()["id"])
        self.assertEqual(entry.unit_type, "Synthetic unauthorized entry")

    async def test_global_email_opt_out_blocks_whatsapp(self):
        lead = str(uuid.uuid4())
        self.db.add(CommunicationConsent(lead_id=lead, organization_id=str(self.a), channel="EMAIL",
                                         purpose="ALL", status="OPTED_OUT"))
        await self.db.commit()
        permitted, _, _ = await ConsentGuard(self.db).evaluate_consent(lead, str(self.a), CommunicationChannel.WHATSAPP)
        self.assertFalse(permitted)

    def test_meta_signature_rejects_invalid_and_accepts_valid_synthetic_body(self):
        body, secret = b'{"synthetic":true}', "synthetic-audit-hmac-secret"
        signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_meta_hmac_signature(body, signature, secret))
        self.assertFalse(verify_meta_hmac_signature(body + b"changed", signature, secret))
        self.assertFalse(verify_meta_hmac_signature(body, None, secret))
