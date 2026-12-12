import os

import asyncpg
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from src.adapters.m365_adapter import query_m365_sources
from src.governance.auth import get_caller_context
from src.governance.hitl import consume_approval, stage_approval
from src.governance.redactor import sanitize_payload

mcp = MCPServer("SentinelMCP")

APP_DB_DSN = os.getenv(
    "APP_DB_DSN",
    "postgresql://sentinel_app:sentinel_app_password@localhost:5432/sentinel_db",
)


async def _write_audit(
    conn: asyncpg.Connection,
    user_id: str,
    role: str,
    client_app: str,
    tool_name: str,
    status: str,
    flags: list[str],
) -> None:
    await conn.execute(
        """
        INSERT INTO audit_events (user_id, user_role, client_app, tool_name, status, governance_flags)
        VALUES ($1, $2, $3, $4, $5, $6)
        """,
        user_id,
        role,
        client_app,
        tool_name,
        status,
        flags,
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def search_enterprise_cases(query: str = "", department: str = "ALL") -> dict:
    """
    Search internal operations and customer cases from PostgreSQL.
    Identity and role are extracted from the verified HTTP Authorization header,
    enforced via PostgreSQL Row-Level Security and PII redaction.
    """
    caller = get_caller_context()
    conn = await asyncpg.connect(APP_DB_DSN)
    try:
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.role', $1, true)", caller.role)

            sql = """
                SELECT case_id, department, summary, invoice_total_rm, confidential_margin_pct
                FROM enterprise_cases
                WHERE ($1 = '' OR summary ILIKE '%' || $1 || '%' OR case_id ILIKE '%' || $1 || '%')
                  AND ($2 = 'ALL' OR department = $2)
                ORDER BY case_id
            """
            records = await conn.fetch(sql, query, department.upper())

            rows = []
            for r in records:
                item = dict(r)
                item["invoice_total_rm"] = float(item["invoice_total_rm"])
                if caller.role == "viewer":
                    item.pop("confidential_margin_pct", None)
                else:
                    item["confidential_margin_pct"] = float(item["confidential_margin_pct"])
                rows.append(item)

            sanitized_rows, flags = sanitize_payload(rows, allow_pii=(caller.role == "admin"))
            await _write_audit(
                conn,
                caller.user_id,
                caller.role,
                caller.client_app,
                "search_enterprise_cases",
                "ALLOWED",
                flags,
            )
    finally:
        await conn.close()

    return {
        "authenticated_user": caller.user_id,
        "enforced_role": caller.role,
        "count": len(sanitized_rows),
        "governance_flags": flags,
        "results": sanitized_rows,
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def approve_vendor_payout(
    case_id: str,
    amount_rm: float,
    reason: str,
    approval_token: str = "",
) -> dict:
    """
    Approve and release a vendor payout for a case (Admin role only).
    Requires a two-step Human-in-the-Loop approval_token before executing.
    """
    caller = get_caller_context()
    conn = await asyncpg.connect(APP_DB_DSN)
    try:
        # 1. Strict RBAC check
        if caller.role != "admin":
            await _write_audit(
                conn,
                caller.user_id,
                caller.role,
                caller.client_app,
                "approve_vendor_payout",
                "DENIED_RBAC",
                ["UNAUTHORIZED_ROLE"],
            )
            return {
                "status": "ACCESS_DENIED",
                "reason": f"Role '{caller.role}' is not permitted to approve vendor payouts.",
            }

        # 2. Two-step HITL confirmation gate
        if not approval_token:
            staged = await stage_approval(
                user_id=caller.user_id,
                action_name="approve_vendor_payout",
                payload={"case_id": case_id, "amount_rm": amount_rm, "reason": reason},
            )
            await _write_audit(
                conn,
                caller.user_id,
                caller.role,
                caller.client_app,
                "approve_vendor_payout",
                "STAGED_HITL",
                ["HITL_CHALLENGE_ISSUED"],
            )
            return staged

        verified_payload = await consume_approval(
            token=approval_token,
            user_id=caller.user_id,
            action_name="approve_vendor_payout",
        )
        if not verified_payload:
            await _write_audit(
                conn,
                caller.user_id,
                caller.role,
                caller.client_app,
                "approve_vendor_payout",
                "DENIED_INVALID_TOKEN",
                ["INVALID_HITL_TOKEN"],
            )
            return {
                "status": "INVALID_APPROVAL_TOKEN",
                "reason": "Approval token is missing, expired, already used, or belongs to another user.",
            }

        await _write_audit(
            conn,
            caller.user_id,
            caller.role,
            caller.client_app,
            "approve_vendor_payout",
            "EXECUTED",
            ["HITL_VERIFIED"],
        )
        return {
            "status": "EXECUTED",
            "approved_by": caller.user_id,
            "payout": verified_payload,
        }
    finally:
        await conn.close()


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def search_m365_knowledge(query: str = "") -> dict:
    """
    Search SharePoint Online SOPs and Microsoft Dataverse records through SentinelMCP.
    Automatically hides CONFIDENTIAL documents from viewers, masks Malaysian PII,
    neutralizes prompt injections inside documents, and logs access to PostgreSQL.
    """
    caller = get_caller_context()
    raw_docs = await query_m365_sources(query=query, role=caller.role)
    sanitized_docs, flags = sanitize_payload(raw_docs, allow_pii=(caller.role == "admin"))

    conn = await asyncpg.connect(APP_DB_DSN)
    try:
        await _write_audit(
            conn,
            caller.user_id,
            caller.role,
            caller.client_app,
            "search_m365_knowledge",
            "ALLOWED",
            flags,
        )
    finally:
        await conn.close()

    return {
        "authenticated_user": caller.user_id,
        "enforced_role": caller.role,
        "count": len(sanitized_docs),
        "governance_flags": flags,
        "documents": sanitized_docs,
    }