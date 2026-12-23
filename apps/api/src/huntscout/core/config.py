from functools import lru_cache
from typing import Literal, Self

from cryptography.fernet import Fernet
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HS_", env_file=".env", extra="ignore")

    # Defaults are the strict ones so that a misconfigured deployment fails to start.
    env: Literal["local", "test", "production"] = "production"
    auth_mode: Literal["dev", "oidc"] = "oidc"
    database_url: str
    dev_jwt_secret: SecretStr | None = None
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    # Encrypts stored data-source credentials. Generate with Fernet.generate_key().
    secret_key: SecretStr | None = None
    # Optional contact (an address or URL) sent to sources that ask clients to identify
    # themselves. Left unset, a generic client name is sent and nothing personal.
    http_contact: str | None = None
    # Where research runs are worked on: inside this process, or by `python -m
    # huntscout.modules.research.worker` started separately ("off" here).
    worker: Literal["inline", "off"] = "inline"

    @model_validator(mode="after")
    def check_secret_key(self) -> Self:
        if self.secret_key is not None:
            try:
                Fernet(self.secret_key.get_secret_value().encode())
            except ValueError as exc:
                raise ValueError("HS_SECRET_KEY is not a valid Fernet key") from exc
        return self

    @model_validator(mode="after")
    def check_auth(self) -> Self:
        if self.auth_mode == "dev":
            if self.env == "production":
                raise ValueError("dev auth is not allowed in production")
            if not self.dev_jwt_secret or len(self.dev_jwt_secret.get_secret_value()) < 32:
                raise ValueError("HS_DEV_JWT_SECRET must be at least 32 characters")
        elif not (self.oidc_issuer and self.oidc_audience and self.oidc_jwks_url):
            raise ValueError("oidc auth needs HS_OIDC_ISSUER, HS_OIDC_AUDIENCE, HS_OIDC_JWKS_URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
