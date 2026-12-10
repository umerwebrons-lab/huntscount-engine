"""Email and password sign-in for local development only. Not mounted in OIDC mode."""

import base64
import hashlib
import hmac
import secrets
import time
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from huntscout.core.config import Settings, get_settings
from huntscout.core.errors import AppError
from huntscout.core.tokens import issue_dev_token
from huntscout.modules.identity.deps import Tx
from huntscout.modules.identity.models import DevCredential, User

router = APIRouter(prefix="/api/v1/auth/dev")

_MAX_FAILURES = 5
_WINDOW_SECONDS = 300
_failures: dict[str, list[float]] = {}


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(min_length=1, max_length=80)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class TokenOut(BaseModel):
    token: str


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return base64.b64encode(salt + _scrypt(password, salt)).decode()


def password_matches(password: str, stored: str) -> bool:
    raw = base64.b64decode(stored)
    return hmac.compare_digest(_scrypt(password, raw[:16]), raw[16:])


# Compared against when the email is unknown, so both cases take similar time.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


@router.post("/register", response_model=TokenOut, status_code=201)
def register(
    body: RegisterIn, session: Session = Tx, settings: Settings = Depends(get_settings)
) -> TokenOut:
    email = body.email.lower()
    subject = f"dev|{uuid4()}"
    user = User(auth_subject=subject, email=email, name=body.name)
    session.add(user)
    session.flush()
    session.add(
        DevCredential(email=email, user_id=user.id, password_hash=hash_password(body.password))
    )
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError(409, "email_taken", "An account with that email already exists.") from exc
    return TokenOut(token=issue_dev_token(settings, subject, email, body.name))


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn, session: Session = Tx, settings: Settings = Depends(get_settings)
) -> TokenOut:
    email = body.email.lower()
    now = time.monotonic()
    recent = [t for t in _failures.get(email, []) if now - t < _WINDOW_SECONDS]
    if len(recent) >= _MAX_FAILURES:
        raise AppError(429, "too_many_attempts", "Too many attempts. Wait a few minutes.")
    row = session.execute(
        select(DevCredential, User)
        .join(User, User.id == DevCredential.user_id)
        .where(DevCredential.email == email)
    ).first()
    stored = row[0].password_hash if row else _DUMMY_HASH
    if not password_matches(body.password, stored) or row is None:
        _failures[email] = [*recent, now]
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
    _failures.pop(email, None)
    user = row[1]
    return TokenOut(token=issue_dev_token(settings, user.auth_subject, user.email, user.name))
