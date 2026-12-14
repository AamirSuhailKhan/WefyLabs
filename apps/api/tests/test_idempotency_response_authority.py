"""Response replay must never bypass current route authentication or authority.

These exercise the installed middleware against real ASGI routes. Operation-level
deduplication belongs inside authenticated services and database transactions.
"""
import uuid

import httpx
import pytest
from fastapi import Depends, FastAPI, HTTPException, Request, Response

from app.infrastructure.middleware.idempotency import IdempotencyMiddleware


@pytest.fixture
def protected_app():
    app = FastAPI()
    app.add_middleware(IdempotencyMiddleware)
    authority = {"alice": "workspace-a", "bob": "workspace-b"}
    calls = []

    async def authorize(request: Request):
        user = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if user not in authority:
            raise HTTPException(401, "Session no longer authorized")
        workspace = request.headers.get("X-Organization-ID", authority[user])
        if workspace != authority[user]:
            raise HTTPException(403, "Workspace membership required")
        return user, workspace

    @app.api_route("/records", methods=["POST", "PATCH", "PUT"])
    async def write(request: Request, identity=Depends(authorize)):
        calls.append((identity, request.method, await request.body()))
        return {"user": identity[0], "workspace": identity[1],
                "method": request.method, "query": request.url.query,
                "payload": (await request.body()).decode()}

    @app.post("/login")
    async def login(request: Request, response: Response):
        user = (await request.json())["user"]
        response.set_cookie("session", user, httponly=True)
        return {"session": user}

    return app, authority, calls


@pytest.mark.parametrize("replay", ["anonymous", "different-user", "revoked", "workspace-removed"])
async def test_replay_requires_current_authority(protected_app, replay):
    app, authority, calls = protected_app
    key = uuid.uuid4().hex
    headers = {"Idempotency-Key": key, "Authorization": "Bearer alice"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        initial = await client.post("/records", headers=headers, json={"value": 1})
        assert initial.status_code == 200
        if replay == "anonymous":
            headers.pop("Authorization")
            expected = 401
        elif replay == "different-user":
            headers["Authorization"] = "Bearer bob"
            expected = 200
        elif replay == "revoked":
            authority.pop("alice")
            expected = 401
        else:
            headers["X-Organization-ID"] = "workspace-a"
            authority["alice"] = "workspace-c"
            expected = 403
        result = await client.post("/records", headers=headers, json={"value": 1})
    assert result.status_code == expected
    if replay == "different-user":
        assert result.json()["workspace"] == "workspace-b"
        assert len(calls) == 2
    else:
        assert len(calls) == 1


@pytest.mark.parametrize("change", ["method", "query", "payload"])
async def test_key_cannot_substitute_a_different_request(protected_app, change):
    app, _, _ = protected_app
    headers = {"Idempotency-Key": uuid.uuid4().hex, "Authorization": "Bearer alice"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/records?source=first", headers=headers, json={"value": 1})
        result = await client.request("PATCH" if change == "method" else "POST",
            "/records?source=second" if change == "query" else "/records?source=first",
            headers=headers, json={"value": 2 if change == "payload" else 1})
    assert result.status_code == 200
    if change == "method":
        assert result.json()["method"] == "PATCH"
    elif change == "query":
        assert result.json()["query"] == "source=second"
    else:
        assert '2' in result.json()["payload"]


async def test_login_tokens_and_cookies_are_not_replayed(protected_app):
    app, _, _ = protected_app
    headers = {"Idempotency-Key": uuid.uuid4().hex}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post("/login", headers=headers, json={"user": "alice"})
        second = await client.post("/login", headers=headers, json={"user": "bob"})
    assert first.json()["session"] == "alice"
    assert second.json()["session"] == "bob"
    assert second.cookies["session"] == "bob"
