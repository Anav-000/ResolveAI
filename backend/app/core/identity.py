"""Development trusted identity and explicit tool permission boundaries.

NOTE: Full authentication and JWT/session RBAC are scheduled for Phase 4.
In Phase 1, the backend derives actor identity from trusted server-side
configuration (or explicit test overrides) and NEVER trusts arbitrary role
claims from client request bodies.
"""

from dataclasses import dataclass

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class ActorContext:
    """Trusted server-side actor identity and permission set."""

    identity: str
    display_name: str
    role: str
    permissions: frozenset[str]


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"cases:read", "knowledge:read"}),
    "stakeholder": frozenset({"cases:read", "cases:create", "cases:comment", "knowledge:read"}),
    "engineer": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "knowledge:read",
            "tools:read_context",
            "tools:search_knowledge",
            "tools:search_cases",
            "tools:record_evidence",
            "tools:update_context",
            "tools:update_classification",
            "tools:request_clarification",
            "tools:mark_context_sufficient",
            "tools:request_human_review",
        }
    ),
    "product_manager": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "knowledge:read",
            "tools:read_context",
            "tools:search_knowledge",
            "tools:search_cases",
            "tools:record_evidence",
            "tools:update_context",
            "tools:update_classification",
            "tools:request_clarification",
            "tools:mark_context_sufficient",
            "tools:request_human_review",
        }
    ),
    "admin": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "knowledge:read",
            "tools:read_context",
            "tools:search_knowledge",
            "tools:search_cases",
            "tools:record_evidence",
            "tools:update_context",
            "tools:update_classification",
            "tools:request_clarification",
            "tools:mark_context_sufficient",
            "tools:request_human_review",
        }
    ),
}


def get_trusted_actor(settings: Settings | None = None) -> ActorContext:
    """Resolve the trusted server-side actor context (never from client role claims)."""
    cfg = settings or get_settings()
    role = cfg.dev_user_role if cfg.dev_user_role in ROLE_PERMISSIONS else "viewer"
    return ActorContext(
        identity=cfg.dev_user_email,
        display_name=cfg.dev_user_name,
        role=role,
        permissions=ROLE_PERMISSIONS[role],
    )
