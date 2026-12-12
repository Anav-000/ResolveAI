"""Password hashing (scrypt) and signed HS256 JWT token utilities."""

import base64
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import json
import secrets
from typing import Any

from app.core.config import Settings
from app.core.exceptions import AppError

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEY_LEN = 32


def hash_password(plain_password: str) -> str:
    """Hash a password with per-user cryptographic salt using scrypt."""
    if not plain_password or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_KEY_LEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    digest_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${digest_b64}"


def verify_password(plain_password: str, stored_hash: str | None) -> bool:
    """Constant-time verification against a stored scrypt password hash."""
    if not plain_password or not stored_hash:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_b64, digest_b64 = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
        derived = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


@dataclass(frozen=True)
class TokenClaims:
    sub: str
    email: str
    role: str
    jti: str
    exp: int
    iat: int


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    settings: Settings,
    jti: str | None = None,
    expires_delta_seconds: int | None = None,
) -> tuple[str, TokenClaims]:
    """Create a signed HS256 JWT access token."""
    now = datetime.now(UTC)
    ttl_seconds = (
        expires_delta_seconds
        if expires_delta_seconds is not None
        else settings.auth_token_expire_minutes * 60
    )
    exp_dt = now + timedelta(seconds=ttl_seconds)
    token_jti = jti or secrets.token_urlsafe(16)
    claims = {
        "sub": user_id,
        "email": email,
        "role": role,
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    header_b64 = _b64url_encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(claims, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"
    return token, TokenClaims(
        sub=user_id,
        email=email,
        role=role,
        jti=token_jti,
        exp=claims["exp"],
        iat=claims["iat"],
    )


def decode_access_token(token: str, *, settings: Settings) -> TokenClaims:
    """Verify HS256 JWT signature and expiration; raise 401 AppError on failure."""
    if not token or token.count(".") != 2:
        raise AppError(
            message="Malformed authentication token",
            code="INVALID_TOKEN",
            status_code=401,
        )
    header_b64, payload_b64, sig_b64 = token.split(".", 2)
    try:
        header: dict[str, Any] = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise ValueError("Unsupported JWT header")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.auth_secret_key.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Signature mismatch")
        payload: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        exp = int(payload["exp"])
        if int(datetime.now(UTC).timestamp()) >= exp:
            raise AppError(
                message="Authentication token has expired",
                code="TOKEN_EXPIRED",
                status_code=401,
            )
        return TokenClaims(
            sub=str(payload["sub"]),
            email=str(payload["email"]),
            role=str(payload["role"]),
            jti=str(payload["jti"]),
            exp=exp,
            iat=int(payload["iat"]),
        )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            message="Invalid authentication token",
            code="INVALID_TOKEN",
            status_code=401,
        ) from exc
