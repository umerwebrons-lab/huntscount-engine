from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt

from huntscout.core.config import Settings
from huntscout.core.errors import AppError

DEV_ISSUER = "huntscout-dev"
DEV_AUDIENCE = "huntscout-api"
DEV_LIFETIME = timedelta(hours=8)


@dataclass(frozen=True)
class Principal:
    subject: str
    email: str
    email_verified: bool
    name: str


def issue_dev_token(settings: Settings, subject: str, email: str, name: str) -> str:
    assert settings.auth_mode == "dev" and settings.dev_jwt_secret  # noqa: S101
    now = datetime.now(UTC)
    claims = {
        "iss": DEV_ISSUER,
        "aud": DEV_AUDIENCE,
        "sub": subject,
        "email": email,
        "email_verified": True,
        "name": name,
        "iat": now,
        "exp": now + DEV_LIFETIME,
    }
    return jwt.encode(claims, settings.dev_jwt_secret.get_secret_value(), algorithm="HS256")


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url)


def verify_token(settings: Settings, token: str) -> Principal:
    options: Any = {"require": ["exp", "iss", "aud", "sub"]}
    try:
        if settings.auth_mode == "dev":
            assert settings.dev_jwt_secret  # noqa: S101
            claims = jwt.decode(
                token,
                settings.dev_jwt_secret.get_secret_value(),
                algorithms=["HS256"],
                issuer=DEV_ISSUER,
                audience=DEV_AUDIENCE,
                options=options,
            )
        else:
            assert settings.oidc_jwks_url  # noqa: S101
            key = _jwks_client(settings.oidc_jwks_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                issuer=settings.oidc_issuer,
                audience=settings.oidc_audience,
                options=options,
            )
    except jwt.PyJWTError as exc:
        raise AppError(401, "unauthorized", "Sign in again.") from exc
    email = str(claims.get("email", "")).strip().lower()
    if not email:
        raise AppError(401, "unauthorized", "The token has no email address.")
    return Principal(
        subject=str(claims["sub"]),
        email=email,
        email_verified=claims.get("email_verified") is True,
        name=str(claims.get("name") or email),
    )
