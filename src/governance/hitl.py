import json
import secrets
from typing import Any

from src.governance.rate_limit import get_redis

APPROVAL_TTL_SECONDS = 600  # 10 minutes


async def stage_approval(
    user_id: str,
    action_name: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Creates a short-lived approval challenge in Redis for mutating MCP tools."""
    r = get_redis()
    token = f"apr_{secrets.token_urlsafe(12)}"
    record = {
        "user_id": user_id,
        "action_name": action_name,
        "payload": payload,
    }
    await r.setex(f"hitl:{token}", APPROVAL_TTL_SECONDS, json.dumps(record))
    return {
        "status": "APPROVAL_REQUIRED",
        "approval_token": token,
        "expires_in_seconds": APPROVAL_TTL_SECONDS,
        "message": (
            f"Human confirmation required before executing '{action_name}'. "
            f"Review the payload and re-invoke with approval_token='{token}'."
        ),
        "staged_payload": payload,
    }


async def consume_approval(
    token: str,
    user_id: str,
    action_name: str,
) -> dict[str, Any] | None:
    """Validates and consumes a single-use approval token bound to the caller and action."""
    r = get_redis()
    key = f"hitl:{token}"
    raw = await r.get(key)
    if not raw:
        return None
    record = json.loads(raw)
    if record.get("user_id") != user_id or record.get("action_name") != action_name:
        return None
    await r.delete(key)  # Single-use token
    return record["payload"]