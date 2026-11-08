"""Account-security requests require current persisted recipient-bound records."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from v6_fixtures import TenantFixture
from app.models.invitation_models import PasswordResetToken
from app.modules.communication.system_email_policy import validate_system_email


class SystemEmailTests(unittest.IsolatedAsyncioTestCase):
    async def test_reset_email_is_reference_recipient_and_expiry_bound(self):
        f = TenantFixture()
        self.addAsyncCleanup(f.teardown)
        await f.setup()
        from app.models.broker import Broker
        broker = await f.db.get(Broker, f.a)
        token = PasswordResetToken(id=uuid.uuid4(), broker_id=f.a, token_hash=uuid.uuid4().hex*2,
            expires_at=datetime.now(UTC)+timedelta(minutes=10))
        f.db.add(token)
        await f.db.commit()
        data = {'purpose':'PASSWORD_RESET','reference_id':str(token.id),'recipient':broker.email}
        self.assertTrue(await validate_system_email(f.db, data))
        self.assertFalse(await validate_system_email(f.db, dict(data, recipient='foreign@example.invalid')))
        self.assertFalse(await validate_system_email(f.db, dict(data, purpose='LEAD_OUTREACH')))
        token.used_at = datetime.now(UTC)
        await f.db.commit()
        self.assertFalse(await validate_system_email(f.db, data))
