# SentinelMCP — Governed Enterprise MCP Gateway

A stateless, security-hardened **Model Context Protocol (MCP)** gateway built with **Python (FastAPI, official MCP SDK v2)**, **PostgreSQL 16 (Row-Level Security)**, **Redis**, and a **C# / .NET 8 MCP Client**.

Designed to solve the primary blocker to enterprise AI agent adoption: letting LLMs query **PostgreSQL, Microsoft Dataverse, and SharePoint Online** without leaking PII, exposing restricted departments, falling victim to indirect prompt injection, or executing unapproved financial mutations.

## Architecture

```mermaid
flowchart LR
    subgraph Clients["Multi-Client Ecosystem (Streamable HTTP)"]
        C1["C# / .NET 8 Console Client<br/>(ModelContextProtocol SDK)"]
        C2["VS Code / Copilot Agent Mode<br/>(.vscode/mcp.json)"]
        C3["Streamlit Governance Console<br/>(Interactive Role Switcher)"]
    end

    subgraph Gateway["SentinelMCP Gateway (FastAPI + Stateless MCP)"]
        AUTH["1. Bearer Auth & Role Context"]
        RL["2. Redis Rate Limiter<br/>(30 req/min per caller)"]
        RBAC["3. Tool RBAC & HITL Gate<br/>(Single-Use Redis Approval Tokens)"]
        REDACT["4. PII & Prompt-Injection<br/>Sanitizer (NRIC, Phone, Directives)"]
    end

    subgraph Data["Enterprise Data & Audit Plane"]
        PG[("PostgreSQL 16<br/>FORCE Row-Level Security<br/>+ Immutable Audit Log")]
        M365["Microsoft Dataverse &<br/>SharePoint Graph Adapter<br/>(Live OAuth2 + Mock Mode)"]
    end

    C1 & C2 & C3 -->|"POST /mcp (Bearer Token)"| AUTH
    AUTH --> RL --> RBAC
    RBAC -->|"SET LOCAL app.role"| PG
    RBAC --> M365
    PG & M365 --> REDACT
    REDACT -->|"Sanitized JSON"| Clients

## Live Governance Proof

### 1. Viewer Role — PostgreSQL RLS & Malaysian PII Redaction
![Viewer RLS and PII Redaction](docs/01-viewer-rls-pii-redaction.png)

### 2. Admin Role — Finance Access with Prompt-Injection Neutralization
![Admin RLS and Prompt Injection Guard](docs/02-admin-rls-prompt-injection-guard.png)

### 3. Two-Step Human-in-the-Loop (HITL) Payout Approval Gate
![Two-Step HITL Approval Gate](docs/03-hitl-two-step-approval.png)

### 4. Cross-Language Proof — C# / .NET 8 Streamable HTTP MCP Client
![C# .NET 8 Cross-Language MCP Proof](docs/04-dotnet-client-proof.png)
