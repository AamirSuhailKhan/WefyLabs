"""Deterministic draft claims must not invent inventory or attendance facts."""
import unittest
from unittest.mock import AsyncMock,Mock,patch

from app.modules.sales_action.message_generator import SalesActionMessageGenerator as Generator
from app.modules.sales_action.taxonomies import SalesActionType as Action,CommunicationChannel as Channel


class MessageTruthTests(unittest.IsolatedAsyncioTestCase):
    def draft(self,action,**kwargs):
        return Generator._generate_template_fallback(action_type=action,lead_name='Synthetic buyer',
            channel=Channel.EMAIL,lang='en',location='Synthetic Harbour',**kwargs)[0]

    async def test_viewing_offer_requests_a_preference_without_claiming_open_slots(self):
        body=self.draft(Action.OFFER_VIEWING).lower()
        self.assertNotIn('slots available',body)
        self.assertIn('check',body)
        self.assertIn('availability',body)

    async def test_missing_listing_details_do_not_invent_price_currency_or_bedrooms(self):
        body=self.draft(Action.SEND_PROPERTY_RECOMMENDATIONS,property_summaries=[{'title':'Synthetic listing'}])
        for invented in ['0 AED','2 BR','verified matching']:
            self.assertNotIn(invented,body)
        self.assertIn('not recorded',body.lower())

    async def test_recorded_fractional_price_is_not_rounded_to_a_different_amount(self):
        body=self.draft(Action.SEND_PROPERTY_RECOMMENDATIONS,property_summaries=[
            {'title':'Synthetic listing','price':'1234.56','currency':'USD','bedrooms':1}])
        self.assertIn('1,234.56 USD',body)

    async def test_post_viewing_message_does_not_claim_attendance_or_today(self):
        body=self.draft(Action.POST_VIEWING_FOLLOW_UP).lower()
        self.assertNotIn('thank you for attending',body)
        self.assertNotIn('today',body)
        self.assertIn('were you able to attend',body)

    async def test_reminder_without_time_does_not_invent_a_scheduled_appointment(self):
        body=self.draft(Action.VIEWING_REMINDER).lower()
        self.assertNotIn('your scheduled time',body)
        self.assertIn('no appointment time',body)

    async def test_provider_key_alone_cannot_activate_unmetered_external_phrasing(self):
        adapter=Mock();adapter.complete=AsyncMock(return_value=Mock(success=True,
            content='{"message_body":"Synthetic unchecked provider claim","safety_status":"VALID"}'))
        with patch.dict('os.environ',{'GEMINI_API_KEY':'synthetic-not-a-provider-key'}),patch(
            'app.modules.ai_agent.llm_router.adapters.google_adapter.GoogleAdapter',return_value=adapter) as constructor:
            _,_,fallback=await Generator.generate_message(Action.OFFER_VIEWING,'Synthetic buyer',Channel.EMAIL)
        constructor.assert_not_called()
        self.assertTrue(fallback)

    async def test_arabic_and_hindi_templates_retain_text_without_encoding_loss(self):
        for language,greeting in [('ar','مرحباً'),('hi','नमस्ते')]:
            for action in [Action.OFFER_VIEWING,Action.SEND_PROPERTY_RECOMMENDATIONS,
                           Action.VIEWING_REMINDER,Action.POST_VIEWING_FOLLOW_UP]:
                with self.subTest(language=language,action=action):
                    body,_,_=await Generator.generate_message(action,'Synthetic buyer',Channel.EMAIL,
                        language=language,property_summaries=[{'title':'Synthetic listing'}])
                    self.assertIn(greeting,body)
                    self.assertNotIn('????',body)
