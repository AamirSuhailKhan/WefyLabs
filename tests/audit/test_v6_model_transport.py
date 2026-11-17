"""Concrete transport denial uses explicit SDK/HTTP doubles, never vendor accounts."""
import os
import sys
import types
import secrets
import unittest
from unittest.mock import AsyncMock,MagicMock,patch

from app.config import settings
from app.modules.ai_agent.llm_router.adapters.openai_adapter import OpenAIAdapter
from app.modules.ai_agent.llm_router.adapters.azure_adapter import AzureOpenAIAdapter
from app.modules.ai_agent.llm_router.adapters.anthropic_adapter import AnthropicAdapter
from app.modules.ai_agent.llm_router.adapters.google_adapter import GoogleAdapter


class ModelTransportTests(unittest.IsolatedAsyncioTestCase):
    def sdk(self):
        response=types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(
            content='Synthetic text',tool_calls=[]),finish_reason='stop')],usage=None,
            content=[types.SimpleNamespace(type='text',text='Synthetic text')],stop_reason='stop')
        client=types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(
            create=AsyncMock(return_value=response))),messages=types.SimpleNamespace(create=AsyncMock(return_value=response)),
            models=types.SimpleNamespace(list=AsyncMock()),close=AsyncMock())
        constructor=MagicMock(return_value=client)
        openai=types.ModuleType('openai');openai.AsyncOpenAI=constructor;openai.AsyncAzureOpenAI=constructor
        anthropic=types.ModuleType('anthropic');anthropic.AsyncAnthropic=constructor
        return constructor,{'openai':openai,'anthropic':anthropic}

    async def test_no_concrete_sdk_client_without_reserved_handoff_even_with_flags_enabled(self):
        for adapter in [OpenAIAdapter('synthetic'),AnthropicAdapter('synthetic'),
            AzureOpenAIAdapter('synthetic','https://example.invalid')]:
            with self.subTest(provider=adapter.provider_name):
                constructor,modules=self.sdk()
                with patch.dict(sys.modules,modules),patch.dict(settings.__dict__,{
                        'AI_EXTERNAL_GENERATION_ENABLED':True,'LIVE_EXTERNAL_ACTIONS_ENABLED':True}):
                    result=await adapter.complete([{'role':'user','content':'Synthetic'}])
                self.assertFalse(result.success);self.assertEqual(result.attempt_status,'NOT_SUBMITTED')
                constructor.assert_not_called()

    async def test_availability_probe_cannot_spend_a_completion_or_open_a_client(self):
        for adapter in [OpenAIAdapter('synthetic'),AnthropicAdapter('synthetic'),
            AzureOpenAIAdapter('synthetic','https://example.invalid')]:
            with self.subTest(provider=adapter.provider_name):
                constructor,modules=self.sdk()
                with patch.dict(sys.modules,modules):result=await adapter.is_available()
                self.assertFalse(result);constructor.assert_not_called()

    async def test_google_cannot_construct_sdk_client_without_reserved_handoff(self):
        from google import genai
        client=MagicMock();chat=MagicMock();chat.send_message=AsyncMock(return_value=types.SimpleNamespace(
            text='Synthetic',candidates=[],usage_metadata=None))
        client.aio.chats.create.return_value=chat
        with patch.object(genai,'Client',return_value=client) as constructor,patch.dict(os.environ,{'ENV':'production'}):
            result=await GoogleAdapter('synthetic',model='synthetic').complete([{'role':'user','content':'Synthetic'}])
        self.assertFalse(result.success);self.assertEqual(result.attempt_status,'NOT_SUBMITTED')
        constructor.assert_not_called()

    async def test_google_availability_probe_is_not_an_external_account_probe(self):
        from google import genai
        client=MagicMock();client.aio.models.get=AsyncMock()
        with patch.object(genai,'Client',return_value=client) as constructor:
            result=await GoogleAdapter('synthetic',model='synthetic').is_available()
        self.assertFalse(result);constructor.assert_not_called()

    async def test_embedding_without_scoped_budget_never_opens_http_client(self):
        from app.modules.knowledge.providers.embedding_provider import GeminiEmbeddingProvider
        client=MagicMock();client.post=AsyncMock(return_value=types.SimpleNamespace(
            raise_for_status=lambda:None,json=lambda:{'embeddings':[{'values':[.1]*768}]}))
        factory=MagicMock();factory.return_value.__aenter__=AsyncMock(return_value=client)
        factory.return_value.__aexit__=AsyncMock()
        with patch('app.modules.knowledge.providers.embedding_provider.httpx.AsyncClient',factory):
            with self.assertRaises(RuntimeError):await GeminiEmbeddingProvider('synthetic').embed_texts(['Synthetic'])
        factory.assert_not_called()

    def test_legacy_extractor_has_no_unscoped_http_or_free_tier_claim(self):
        from app.modules.enrichment.extractors.llm_extractor import LLMExtractor
        factory=MagicMock();factory.return_value.__enter__.return_value.post.return_value=types.SimpleNamespace(
            status_code=200,json=lambda:{'candidates':[{'content':{'parts':[{'text':'{"full_name":"Synthetic"}'}]}}]})
        with patch('httpx.Client',factory):result=LLMExtractor('synthetic').extract('Synthetic notes',{})
        factory.assert_not_called()
        self.assertIsNone(result['token_cost'])
        self.assertEqual(result['extraction_status'],'CONFIGURATION_REQUIRED')
        self.assertNotIn('full_name',result)

    async def test_cohere_reranking_without_budget_never_constructs_paid_sdk(self):
        from app.modules.knowledge.providers.reranker_provider import CohereRerankerProvider
        module=types.ModuleType('cohere');module.Client=MagicMock()
        module.Client.return_value.rerank.return_value=types.SimpleNamespace(results=[])
        with patch.dict(sys.modules,{'cohere':module}):
            with self.assertRaises(RuntimeError):await CohereRerankerProvider('synthetic').rerank('Synthetic',[])
        module.Client.assert_not_called()

    def staging_settings(self,**changes):
        from app.common.config.validated_settings import EnterpriseSettings
        values={'ENV':'staging','DATABASE_URL':'postgresql+asyncpg://synthetic:synthetic@127.0.0.1/synthetic',
            'SECRET_KEY':secrets.token_hex(32),'SUPABASE_JWT_SECRET':secrets.token_hex(32),
            'WHATSAPP_VERIFY_TOKEN':secrets.token_hex(32),'RAZORPAY_ENVIRONMENT':'test',
            'AI_EXTERNAL_GENERATION_ENABLED':False,'LIVE_EXTERNAL_ACTIONS_ENABLED':False,
            'GEMINI_API_KEY':None,'OPENAI_API_KEY':None,'ANTHROPIC_API_KEY':None,
            'KNOWLEDGE_OCR_PROVIDER':'tesseract'}
        values.update(changes);return EnterpriseSettings(**values)

    def test_staging_can_boot_with_model_transports_disabled_and_no_vendor_key(self):
        for provider in ['gemini','openai','anthropic']:
            with self.subTest(provider=provider):
                configured=self.staging_settings(AI_PROVIDER=provider)
                self.assertFalse(configured.AI_EXTERNAL_GENERATION_ENABLED)

    def test_enabled_staging_model_still_requires_the_selected_vendor_credentials(self):
        with self.assertRaises(ValueError):
            self.staging_settings(AI_EXTERNAL_GENERATION_ENABLED=True,LIVE_EXTERNAL_ACTIONS_ENABLED=True)
