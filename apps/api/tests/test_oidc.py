from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from huntscout.core import tokens
from huntscout.core.config import Settings
from huntscout.core.errors import AppError

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
SETTINGS = Settings(
    env="production",
    auth_mode="oidc",
    database_url="unused",
    oidc_issuer="https://issuer.example",
    oidc_audience="huntscout",
    oidc_jwks_url="https://issuer.example/jwks",
)


@pytest.fixture(autouse=True)
def jwks(monkeypatch):
    client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=KEY.public_key())
    )
    monkeypatch.setattr(tokens, "_jwks_client", lambda _: client)


def sign(**overrides):
    claims = {
        "iss": "https://issuer.example",
        "aud": "huntscout",
        "sub": "user_1",
        "email": "A@Example.com",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    } | overrides
    return jwt.encode(claims, KEY, algorithm="RS256")


def test_valid_token_and_unverified_email():
    principal = tokens.verify_token(SETTINGS, sign())
    assert (principal.subject, principal.email) == ("user_1", "a@example.com")
    assert principal.email_verified is False
    assert tokens.verify_token(SETTINGS, sign(email_verified=True)).email_verified is True


@pytest.mark.parametrize(
    "overrides",
    [{"iss": "https://evil.example"}, {"aud": "other"}, {"exp": 1}, {"email": ""}],
)
def test_wrong_claims_are_rejected(overrides):
    with pytest.raises(AppError):
        tokens.verify_token(SETTINGS, sign(**overrides))


def test_symmetric_algorithm_is_rejected():
    forged = jwt.encode({"sub": "x"}, "k" * 40, algorithm="HS256")
    with pytest.raises(AppError):
        tokens.verify_token(SETTINGS, forged)
