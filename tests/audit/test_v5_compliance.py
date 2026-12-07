"""Local evidence of customer-facing compliance claim/erasure semantics."""
import unittest
import uuid

import test_v5_security as boundary_fixtures
from app.models.lead import Lead


class ComplianceTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fixture = boundary_fixtures.ActualTenantBoundaryTests(methodName="test_authenticated_a_cannot_read_b_inventory_project")
        await self.fixture.asyncSetUp()

    async def asyncTearDown(self):
        await self.fixture.asyncTearDown()

    async def test_reproduces_hardcoded_compliance_claims_and_incomplete_forget(self):
        client, db = self.fixture.client, self.fixture.db
        status = await client.get("/api/v1/compliance/security-status")
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()["soc2_readiness"], "compliant")
        self.assertEqual(status.json()["iso27001_readiness"], "compliant")
        self.assertIn("Strict", status.json()["tenant_isolation"])
        lead = Lead(id=uuid.uuid4(), broker_id=self.fixture.a, organization_id=self.fixture.a,
                    name="Synthetic erasure subject", phone="+19995550111", email="remaining@example.invalid",
                    source="audit", status="active")
        db.add(lead)
        await db.commit()
        response = await client.post("/api/v1/compliance/gdpr/forget", json={"lead_id": str(lead.id)})
        self.assertEqual(response.status_code, 200, response.text)
        await db.refresh(lead)
        self.assertEqual(lead.name, "Anonymized GDPR Subject")
        self.assertEqual(lead.email, "remaining@example.invalid", "Current success response leaves email identifiable")
