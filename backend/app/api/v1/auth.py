"""REST API endpoints for JWT login, current authenticated user, logout, and explicit demo accounts."""

from datetime import UTC, datetime
import json

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.identity import ActorContext, ROLE_PERMISSIONS, authenticate_bearer_actor
from app.core.logging import request_id_ctx
from app.core.security import create_access_token, verify_password
from app.models import AuditEvent, AuthSession, Role, User
from app.models.base import utc_now
from app.schemas.auth import (
    AuthenticatedUserDTO,
    DemoAccountSummaryDTO,
    DemoAccountsCatalogDTO,
    LoginRequest,
    LoginResponseDTO,
)
from app.schemas.common import ApiResponse, success_response

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_authenticated_actor(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_resolveai_actor: str | None = Header(default=None, alias="X-ResolveAI-Actor"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActorContext:
    """FastAPI dependency enforcing signed JWT authentication on protected routes."""
    return authenticate_bearer_actor(
        authorization,
        spoofed_actor_header=x_resolveai_actor,
        db=db,
        settings=settings,
    )


@router.post(
    "/login",
    response_model=ApiResponse[LoginResponseDTO],
    summary="Authenticate with email and password to receive a signed JWT access token",
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[LoginResponseDTO]:
    email = payload.email.strip().lower()
    row = (
        db.query(User, Role)
        .join(Role, User.role_id == Role.id)
        .filter(User.email == email)
        .one_or_none()
    )

    if row is None or not verify_password(payload.password, row[0].password_hash):
        db.add(
            AuditEvent(
                actor_identity=email,
                action="auth.login_failed",
                entity_type="auth",
                entity_id=row[0].id if row else None,
                details_json=json.dumps({"reason": "invalid_credentials"}),
                request_id=request_id_ctx.get(),
            )
        )
        db.commit()
        raise AppError(
            message="Invalid email or password",
            code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user, role = row
    if not user.is_active:
        db.add(
            AuditEvent(
                actor_id=user.id,
                actor_identity=user.email,
                action="auth.login_denied_inactive",
                entity_type="user",
                entity_id=user.id,
                request_id=request_id_ctx.get(),
            )
        )
        db.commit()
        raise AppError(
            message="User account is inactive",
            code="INACTIVE_USER",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.is_demo_account and (
        not settings.demo_auth_enabled or settings.environment.lower() == "production"
    ):
        raise AppError(
            message="Demo account login is disabled in this environment",
            code="DEMO_AUTH_DISABLED",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    role_name = role.name if role.name in ROLE_PERMISSIONS else "viewer"
    token, claims = create_access_token(
        user_id=user.id,
        email=user.email,
        role=role_name,
        settings=settings,
    )
    expires_at = datetime.fromtimestamp(claims.exp, tz=UTC)
    db.add(
        AuthSession(
            jti=claims.jti,
            user_id=user.id,
            expires_at=expires_at,
        )
    )
    db.add(
        AuditEvent(
            actor_id=user.id,
            actor_identity=user.email,
            action="auth.login_success",
            entity_type="auth_session",
            entity_id=claims.jti,
            details_json=json.dumps({"role": role_name}),
            request_id=request_id_ctx.get(),
        )
    )
    db.commit()

    return success_response(
        LoginResponseDTO(
            access_token=token,
            expires_at=expires_at,
            user=AuthenticatedUserDTO(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                role=role_name,
                permissions=sorted(ROLE_PERMISSIONS[role_name]),
                is_demo_account=user.is_demo_account,
            ),
        )
    )


@router.get(
    "/me",
    response_model=ApiResponse[AuthenticatedUserDTO],
    summary="Return the currently authenticated user identity, role, and permissions",
)
def get_me(
    actor: ActorContext = Depends(get_authenticated_actor),
    db: Session = Depends(get_db),
) -> ApiResponse[AuthenticatedUserDTO]:
    user = db.query(User).filter(User.id == actor.user_id).one()
    return success_response(
        AuthenticatedUserDTO(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=actor.role,
            permissions=sorted(actor.permissions),
            is_demo_account=user.is_demo_account,
        )
    )


@router.post(
    "/logout",
    response_model=ApiResponse[dict[str, str]],
    summary="Revoke the active JWT session server-side",
)
def logout(
    actor: ActorContext = Depends(get_authenticated_actor),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    if actor.jti:
        sess = db.query(AuthSession).filter(AuthSession.jti == actor.jti).one_or_none()
        if sess is not None and sess.revoked_at is None:
            sess.revoked_at = utc_now()
    db.add(
        AuditEvent(
            actor_id=actor.user_id,
            actor_identity=actor.identity,
            action="auth.logout",
            entity_type="auth_session",
            entity_id=actor.jti,
            request_id=request_id_ctx.get(),
        )
    )
    db.commit()
    return success_response({"status": "logged_out"})


@router.get(
    "/demo-accounts",
    response_model=ApiResponse[DemoAccountsCatalogDTO],
    summary="List non-privileged demo login accounts ONLY when demo auth mode is explicitly enabled",
)
def list_demo_accounts(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[DemoAccountsCatalogDTO]:
    if not settings.demo_auth_enabled or settings.environment.lower() == "production":
        return success_response(DemoAccountsCatalogDTO(demo_auth_enabled=False, accounts=[]))

    rows = (
        db.query(User, Role)
        .join(Role, User.role_id == Role.id)
        .filter(User.is_demo_account.is_(True), User.is_active.is_(True))
        .order_by(Role.name.asc(), User.email.asc())
        .all()
    )
    # Never expose unrestricted administrator demo accounts in unauthenticated listing
    accounts = [
        DemoAccountSummaryDTO(
            email=u.email,
            display_name=u.display_name,
            role=r.name,
            demo_password_hint="Configured via DEMO_ACCOUNT_PASSWORD",
        )
        for u, r in rows
        if r.name != "admin"
    ]
    return success_response(DemoAccountsCatalogDTO(demo_auth_enabled=True, accounts=accounts))
