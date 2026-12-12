"""Development trusted identity and explicit tool permission boundaries.

NOTE: Full authentication and JWT/session RBAC are scheduled for Phase 4.
In Phase 1, the backend derives actor identity from trusted server-side
configuration (or explicit test overrides) and NEVER trusts arbitrary role
claims from client request bodies.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class ActorContext:
    """Trusted server-side actor identity and permission set."""

    identity: str
    display_name: str
    role: str
    permissions: frozenset[str]


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"cases:read", "knowledge:read"}),
    "stakeholder": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "cases:approve_prd",
            "cases:resolve_conflict",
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
            "tools:product_discovery",
            "tools:product_prd",
            "tools:product_conflict",
            "tools:product_approval",
            "tools:product_tickets",
        }
    ),
    "engineer": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "cases:approve_engineering",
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
            "tools:sandbox_inspect",
            "tools:sandbox_read",
            "tools:sandbox_patch",
            "tools:sandbox_test",
            "tools:engineering_review",
            "tools:escalate",
            "tools:product_discovery",
        }
    ),
    "product_manager": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "cases:approve_engineering",
            "cases:approve_prd",
            "cases:resolve_conflict",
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
            "tools:sandbox_inspect",
            "tools:sandbox_read",
            "tools:sandbox_patch",
            "tools:sandbox_test",
            "tools:engineering_review",
            "tools:escalate",
            "tools:product_discovery",
            "tools:product_prd",
            "tools:product_conflict",
            "tools:product_approval",
            "tools:product_tickets",
        }
    ),
    "admin": frozenset(
        {
            "cases:read",
            "cases:create",
            "cases:comment",
            "cases:run_agent",
            "cases:approve_engineering",
            "cases:approve_prd",
            "cases:resolve_conflict",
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
            "tools:sandbox_inspect",
            "tools:sandbox_read",
            "tools:sandbox_patch",
            "tools:sandbox_test",
            "tools:engineering_review",
            "tools:escalate",
            "tools:product_discovery",
            "tools:product_prd",
            "tools:product_conflict",
            "tools:product_approval",
            "tools:product_tickets",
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


def resolve_actor_from_header(
    actor_email: str | None,
    *,
    db: Session,
    settings: Settings | None = None,
) -> ActorContext:
    """
    Resolve an optional `X-ResolveAI-Actor` identity strictly from server-side
    persisted `users` + `roles` records (never accepting arbitrary client role claims).
    Falls back to `get_trusted_actor` when no header is supplied.
    """
    cfg = settings or get_settings()
    if not actor_email or not actor_email.strip():
        return get_trusted_actor(cfg)

    cleaned = actor_email.strip().lower()
    if cleaned == cfg.dev_user_email.lower():
        return get_trusted_actor(cfg)

    from app.models import Role, User

    row = (
        db.query(User, Role)
        .join(Role, User.role_id == Role.id)
        .filter(User.email == cleaned, User.is_active.is_(True))
        .one_or_none()
    )
    if row is None:
        raise AppError(
            message=f"Unknown or inactive trusted actor '{cleaned}'",
            code="UNAUTHORISED_ACTOR",
            status_code=403,
        )
    user, role = row
    role_name = role.name if role.name in ROLE_PERMISSIONS else "viewer"
    return ActorContext(
        identity=user.email,
        display_name=user.display_name,
        role=role_name,
        permissions=ROLE_PERMISSIONS[role_name],
    )
