"""Unified errors retain caller-defined HTTP semantics without changing the envelope."""
import unittest
from fastapi import FastAPI, HTTPException
from httpx import AsyncClient, ASGITransport
from app.infrastructure.errors.handlers import register_exception_handlers


class ErrorHeaderTests(unittest.IsolatedAsyncioTestCase):
    async def check_error(self, status, headers):
        app=FastAPI()
        register_exception_handlers(app)

        @app.get('/probe')
        def probe():
            raise HTTPException(status_code=status, detail='Synthetic unavailable action', headers=headers)

        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
            result=await client.get('/probe')
        self.assertEqual(result.status_code,status)
        self.assertEqual(result.json()['detail'],'Synthetic unavailable action')
        self.assertEqual(result.json()['error']['path'],'/probe')
        for name,value in (headers or {}).items():
            self.assertEqual(result.headers[name],value)

    async def test_authentication_challenge_is_preserved(self):
        await self.check_error(401,{'WWW-Authenticate':'Bearer','Cache-Control':'no-store'})

    async def test_retry_and_cache_policy_is_preserved(self):
        await self.check_error(429,{'Retry-After':'60','Cache-Control':'no-store'})

    async def test_optional_headers_do_not_change_error_envelope(self):
        await self.check_error(404,None)
