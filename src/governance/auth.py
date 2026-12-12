from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import HTTPException, status


@dataclass(frozen=True)
class CallerContext:
    user_id: str
    role: str        # "viewer" | "operator" | "admin"
    department: str
    client_app: str


# Demo API keys (swap or extend with JWT validation in production)
DEMO_TOKENS: dict[str, tuple[str, str, str]] = {
    "sk-viewer-demo": ("intern.ali", "viewer", "LOGISTICS"),
    "sk-operator-demo": ("ops.sarah", "operator", "OPERATIONS"),
    "sk-admin-demo": ("finance.lead", "admin", "FINANCE"),
}

_caller_ctx: ContextVar[CallerContext | None] = ContextVar("caller_ctx", default=None)


def resolve_token(auth_header: str | None, client_app: str = "unknown") -> CallerContext:
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
        )
    token = auth_header.removeprefix("Bearer ").strip()
    user_tuple = DEMO_TOKENS.get(token)
    if not user_tuple:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unrecognized API token.",
        )
    user_id, role, dept = user_tuple
    return CallerContext(user_id=user_id, role=role, department=dept, client_app=client_app)


def set_caller_context(ctx: CallerContext):
    return _caller_ctx.set(ctx)


def get_caller_context() -> CallerContext:
    ctx = _caller_ctx.get()
    if ctx is None:
        return CallerContext("anonymous", "viewer", "NONE", "unknown")
    return ctx