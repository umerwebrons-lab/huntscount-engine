"""Credentials at rest: encrypted with a server key, never returned and never logged."""

import json

from cryptography.fernet import Fernet, InvalidToken

from huntscout.core.config import Settings
from huntscout.core.errors import AppError


def _fernet(settings: Settings) -> Fernet:
    if settings.secret_key is None:
        raise AppError(
            503,
            "no_secret_key",
            "The server has no HS_SECRET_KEY, so credentials cannot be stored. See the README.",
        )
    return Fernet(settings.secret_key.get_secret_value().encode())


def seal(settings: Settings, values: dict[str, str]) -> bytes:
    return _fernet(settings).encrypt(json.dumps(values).encode())


def unseal(settings: Settings, blob: bytes) -> dict[str, str]:
    try:
        values: dict[str, str] = json.loads(_fernet(settings).decrypt(blob))
    except InvalidToken as exc:
        raise AppError(
            409,
            "credential_unreadable",
            "The stored credential cannot be read with the current server key. Enter it again.",
        ) from exc
    return values
