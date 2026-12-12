import asyncio
import json
import httpx2 as httpx
import streamlit as st
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MCP_URL = "http://127.0.0.1:8000/mcp"
AUDIT_URL = "http://127.0.0.1:8000/audit/logs"

ROLES = {
    "Intern / Viewer (sk-viewer-demo)": "sk-viewer-demo",
    "Ops Operator (sk-operator-demo)": "sk-operator-demo",
    "Finance Admin (sk-admin-demo)": "sk-admin-demo",
}


async def call_mcp_tool(token: str, tool_name: str, arguments: dict) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Client-App": "streamlit-governance-console",
    }
    async with httpx.AsyncClient(
        headers=headers,
        timeout=httpx.Timeout(30.0, read=300.0),
    ) as http_client:
        async with streamable_http_client(MCP_URL, http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                res = await session.call_tool(tool_name, arguments=arguments)
                for block in res.content:
                    if hasattr(block, "text"):
                        return json.loads(block.text)
                return {"raw": str(res)}


st.set_page_config(page_title="SentinelMCP Governance Console", layout="wide")
st.title("SentinelMCP — Governed Enterprise MCP Gateway")
st.caption("PostgreSQL RLS • RBAC • Malaysian PII & Prompt-Injection Redaction • Two-Step HITL Approvals")

with st.sidebar:
    st.header("Caller Identity")
    selected_label = st.selectbox("Active Bearer Token", list(ROLES.keys()))
    active_token = ROLES[selected_label]
    st.info(
        "**Expected Policy:**\n"
        "- **Viewer:** Hides `FINANCE` rows, margins, `CONFIDENTIAL` M365 docs & masks NRIC/phone/email.\n"
        "- **Operator:** Sees `OPERATIONS`/`LOGISTICS` margins; blocked from payouts.\n"
        "- **Admin:** Full access + HITL payouts; prompt injections stay blocked."
    )

col_left, col_right = st.columns([3, 2])

with col_left:
    tab1, tab2, tab3 = st.tabs([
        "1. PostgreSQL Cases (RLS)",
        "2. SharePoint & Dataverse",
        "3. HITL Payout Approval",
    ])

    with tab1:
        q_cases = st.text_input("Search cases (keyword or ID)", key="q_cases")
        dept = st.selectbox("Department filter", ["ALL", "LOGISTICS", "OPERATIONS", "FINANCE"])
        if st.button("Run search_enterprise_cases", type="primary"):
            out = asyncio.run(call_mcp_tool(active_token, "search_enterprise_cases", {"query": q_cases, "department": dept}))
            st.json(out)

    with tab2:
        q_m365 = st.text_input("Search SharePoint / Dataverse", key="q_m365")
        if st.button("Run search_m365_knowledge", type="primary"):
            out = asyncio.run(call_mcp_tool(active_token, "search_m365_knowledge", {"query": q_m365}))
            st.json(out)

    with tab3:
        st.markdown("**Step 1:** Request a vendor payout (stages a single-use approval token in Redis).")
        c_id = st.text_input("Case ID", value="CASE-2026-104")
        amt = st.number_input("Amount (RM)", min_value=100.0, value=5000.0, step=100.0)
        rsn = st.text_input("Reason", value="Port Klang demurrage waiver settlement")
        if st.button("Stage Payout Request"):
            out = asyncio.run(
                call_mcp_tool(active_token, "approve_vendor_payout", {"case_id": c_id, "amount_rm": amt, "reason": rsn})
            )
            if "approval_token" in out:
                st.session_state["pending_token"] = out["approval_token"]
            st.json(out)

        st.divider()
        st.markdown("**Step 2:** Confirm execution with the staged `approval_token`.")
        tok = st.text_input("Approval Token", value=st.session_state.get("pending_token", ""))
        if st.button("Confirm & Execute Payout", type="primary"):
            out = asyncio.run(
                call_mcp_tool(
                    active_token,
                    "approve_vendor_payout",
                    {"case_id": c_id, "amount_rm": amt, "reason": rsn, "approval_token": tok},
                )
            )
            st.json(out)

with col_right:
    st.subheader("Live Audit Log (`/audit/logs`)")
    if st.button("Refresh Audit Trail"):
        pass
    try:
        logs = httpx.get(AUDIT_URL, timeout=5.0).json()
        st.dataframe(logs, width="stretch", hide_index=True)
    except Exception as exc:
        st.error(f"Could not reach FastAPI gateway at {AUDIT_URL}: {exc}")