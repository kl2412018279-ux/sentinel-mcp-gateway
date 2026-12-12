import contextlib
import os

import asyncpg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from src.governance.auth import resolve_token, set_caller_context
from src.governance.rate_limit import enforce_rate_limit
from src.server import APP_DB_DSN, mcp


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="SentinelMCP Gateway", lifespan=lifespan)


@app.middleware("http")
async def auth_and_ratelimit_middleware(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        try:
            client_app = request.headers.get("X-Client-App", "mcp-http-client")
            ctx = resolve_token(request.headers.get("Authorization"), client_app=client_app)
            await enforce_rate_limit(ctx.user_id, limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MIN", "30")))
            set_caller_context(ctx)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    return await call_next(request)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "SentinelMCP"}


@app.get("/audit/logs")
async def get_audit_logs(limit: int = 20):
    conn = await asyncpg.connect(APP_DB_DSN)
    try:
        rows = await conn.fetch(
            """
            SELECT id, user_id, user_role, client_app, tool_name, status, governance_flags, created_at
            FROM audit_events
            ORDER BY id DESC
            LIMIT $1
            """,
            limit,
        )
        return [
            {**dict(r), "created_at": r["created_at"].isoformat()}
            for r in rows
        ]
    finally:
        await conn.close()


app.mount("/", mcp.streamable_http_app(stateless_http=True))