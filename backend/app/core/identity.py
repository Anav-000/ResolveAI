"""Server-validated authentication, RBAC permission matrix, and resource ownership enforcement."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decode_access_token


@dataclass(frozen=True)
class ActorContext:
    """Trusted server-validated actor identity, role, and permission set."""

    identity: str
    display_name: str
    role: str
    permissions: frozenset[str]
    user_id: str | None = None
    jti: str | None = None


_VIEWER_PERMS = frozenset(
    {"cases:read", "knowledge:read", "audit:read", "observability:read"}
)

_STAKEHOLDER_BASE_PERMS = frozenset(
    {
        "cases:read",
        "cases:create",
        "cases:comment",
        "cases:run_agent",
        "cases:approve_prd",
        "cases:resolve_conflict",
        "cases:validate_resolution",
        "followups:read",
        "followups:create",
        "followups:manage",
        "followups:acknowledge",
        "resolution:request",
        "resolution:validate",
        "cases:reopen",
        "knowledge:read",
        "knowledge:propose",
        "audit:read",
        "observability:read",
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
        "tools:followup_manage",
        "tools:resolution_request",
        "tools:knowledge_read",
        "tools:knowledge_propose",
    }
)

_ENGINEER_PERMS = frozenset(
    {
        "cases:read",
        "cases:create",
        "cases:comment",
        "cases:run_agent",
        "cases:approve_engineering",
        "cases:investigate",
        "tickets:update",
        "followups:read",
        "followups:create",
        "followups:manage",
        "followups:acknowledge",
        "resolution:request",
        "cases:reopen",
        "knowledge:read",
        "knowledge:propose",
        "sandbox:reset",
        "audit:read",
        "observability:read",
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
        "tools:ticket_manage",
        "tools:followup_manage",
        "tools:resolution_request",
        "tools:knowledge_read",
        "tools:knowledge_propose",
    }
)

_PM_PERMS = frozenset(
    _STAKEHOLDER_BASE_PERMS
    | _ENGINEER_PERMS
    | {
        "tickets:assign",
        "knowledge:approve",
        "followups:evaluate",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": _VIEWER_PERMS,
    "stakeholder": _STAKEHOLDER_BASE_PERMS,
    "ops_stakeholder": _STAKEHOLDER_BASE_PERMS,
    "compliance_stakeholder": _STAKEHOLDER_BASE_PERMS
    | frozenset({"knowledge:approve"}),
    "engineer": _ENGINEER_PERMS,
    "product_manager": _PM_PERMS,
    "admin": _PM_PERMS | frozenset({"users:manage", "cases:admin"}),
}


def get_trusted_actor(settings: Settings | None = None) -> ActorContext:
    """Resolve fallback configured actor for internal non-HTTP scripts/unit tests only."""
    cfg = settings or get_settings()
    role = cfg.dev_user_role if cfg.dev_user_role in ROLE_PERMISSIONS else "viewer"
    return ActorContext(
        identity=cfg.dev_user_email,
        display_name=cfg.dev_user_name,
        role=role,
        permissions=ROLE_PERMISSIONS[role],
    )


def authenticate_bearer_actor(
    authorization_header: str | None,
    *,
    spoofed_actor_header: str | None,
    db: Session,
    settings: Settings | None = None,
) -> ActorContext:
    """
    Validate signed JWT Bearer token against persisted User, Role, and non-revoked AuthSession.
    Explicitly rejects `X-ResolveAI-Actor` spoofing headers and missing/invalid tokens.
    """
    cfg = settings or get_settings()
    if spoofed_actor_header is not None:
        raise AppError(
            message="Untrusted X-ResolveAI-Actor header is not permitted; authenticate via Bearer token.",
            code="SPOOFED_ACTOR_REJECTED",
            status_code=403,
        )

    if not authorization_header or not authorization_header.lower().startswith("bearer "):
        raise AppError(
            message="Authentication credentials required (Bearer token missing).",
            code="UNAUTHENTICATED",
            status_code=401,
        )

    token = authorization_header[7:].strip()
    claims = decode_access_token(token, settings=cfg)

    from app.models import AuthSession, Role, User
    from app.models.base import utc_now

    session_row = (
        db.query(AuthSession)
        .filter(AuthSession.jti == claims.jti)
        .one_or_none()
    )
    if session_row is None or session_row.revoked_at is not None:
        raise AppError(
            message="Authentication session is invalid or has been logged out.",
            code="SESSION_REVOKED",
            status_code=401,
        )
    exp_dt = session_row.expires_at
    if exp_dt.tzinfo is None:
        from datetime import UTC

        exp_dt = exp_dt.replace(tzinfo=UTC)
    if utc_now() >= exp_dt:
        raise AppError(
            message="Authentication session has expired.",
            code="TOKEN_EXPIRED",
            status_code=401,
        )

    row = (
        db.query(User, Role)
        .join(Role, User.role_id == Role.id)
        .filter(User.id == claims.sub)
        .one_or_none()
    )
    if row is None or not row[0].is_active:
        raise AppError(
            message="Authenticated user account is inactive or missing.",
            code="INACTIVE_USER",
            status_code=401,
        )

    user, role = row
    role_name = role.name if role.name in ROLE_PERMISSIONS else "viewer"
    return ActorContext(
        identity=user.email,
        display_name=user.display_name,
        role=role_name,
        permissions=ROLE_PERMISSIONS[role_name],
        user_id=user.id,
        jti=claims.jti,
    )


def enforce_case_access(
    db: Session,
    *,
    case: object,
    actor: ActorContext,
    require_owner_for_restricted: bool = True,
) -> None:
    """
    Enforce case-level ownership & visibility authorization to block IDOR across
    restricted cases and workspaces.
    """
    if "cases:admin" in actor.permissions or actor.role == "admin":
        return

    visibility = getattr(case, "visibility", "team")
    if visibility != "restricted" or not require_owner_for_restricted:
        return

    case_id = getattr(case, "id")
    owner_identity = (getattr(case, "owner_identity", None) or getattr(case, "requester_identity", "")).lower()
    if actor.identity.lower() == owner_identity or (
        actor.user_id is not None and actor.user_id == getattr(case, "requester_id", None)
    ):
        return

    # Also allow explicitly listed stakeholders on ProductRequirement or assigned engineers on tickets
    from app.models import EngineeringTicket, ProductRequirement

    req = db.query(ProductRequirement).filter(ProductRequirement.case_id == case_id).one_or_none()
    if req is not None and actor.identity.lower() in (req.stakeholder_identities_json or "").lower():
        return
    assigned_ticket = (
        db.query(EngineeringTicket)
        .filter(
            EngineeringTicket.case_id == case_id,
            EngineeringTicket.owner_identity == actor.identity,
        )
        .first()
    )
    if assigned_ticket is not None:
        return

    raise AppError(
        message="You are not authorized to access this restricted case or workspace.",
        code="CASE_ACCESS_DENIED",
        status_code=403,
    )
