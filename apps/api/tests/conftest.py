import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text

ADMIN_URL = os.environ.get(
    "HS_TEST_ADMIN_URL", "postgresql+psycopg://postgres@127.0.0.1:54329/huntscout_test"
)
APP_URL = make_url(ADMIN_URL).set(username="huntscout_app").render_as_string(hide_password=False)

if not str(make_url(ADMIN_URL).database).endswith("_test"):
    raise RuntimeError("tests drop data: the database name must end in _test")

os.environ.update(
    HS_ENV="test",
    HS_AUTH_MODE="dev",
    HS_DEV_JWT_SECRET="test-only-secret-that-is-long-enough-0000",
    HS_DATABASE_URL=APP_URL,
    HS_MIGRATION_DATABASE_URL=ADMIN_URL,
    # A throwaway key for the test database only.
    HS_SECRET_KEY="dGVzdC1vbmx5LWtleS0wMDAwMDAwMDAwMDAwMDAwMDA=",
    HS_HTTP_CONTACT="",
    # Tests drive the research worker themselves, one step at a time.
    HS_WORKER="off",
)

API_DIR = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def admin_engine() -> Iterator[Engine]:
    url = make_url(ADMIN_URL)
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        conn.execute(text(f'drop database if exists "{url.database}" with (force)'))
        conn.execute(text(f'create database "{url.database}"'))
    server.dispose()
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "migrations"))
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = create_engine(ADMIN_URL)
    yield engine
    engine.dispose()


def _no_network(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"a test tried to reach the network: {request.url}")


@pytest.fixture(autouse=True)
def offline() -> Iterator[None]:
    """No test reaches a real data source unless it installs a transport of its own."""
    from huntscout.modules.providers import http
    from huntscout.modules.providers.connectors import spapi

    http.transport = httpx.MockTransport(_no_network)
    http.reset_breakers()
    spapi.reset_tokens()
    yield
    http.transport = None


@pytest.fixture
def client(admin_engine: Engine) -> Iterator[TestClient]:
    from huntscout.main import create_app
    from huntscout.modules.identity import dev_auth

    dev_auth._failures.clear()
    with admin_engine.begin() as conn:
        conn.execute(text("truncate users, organizations cascade"))
    with TestClient(create_app()) as test_client:
        yield test_client


@dataclass
class Account:
    client: TestClient
    email: str
    token: str

    def headers(self, org_id: str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.token}"}
        if org_id:
            headers["X-Org-Id"] = org_id
        return headers

    def user_id(self) -> str:
        return str(self.client.get("/api/v1/me", headers=self.headers()).json()["id"])

    def create_org(self, name: str = "Acme") -> str:
        response = self.client.post(
            "/api/v1/organizations", json={"name": name}, headers=self.headers()
        )
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    def join(self, owner: "Account", org_id: str, role: str) -> None:
        invite = owner.client.post(
            "/api/v1/invitations",
            json={"email": self.email, "role": role},
            headers=owner.headers(org_id),
        )
        assert invite.status_code == 201, invite.text
        accepted = self.client.post(
            "/api/v1/invitations/accept",
            json={"org_id": org_id, "token": invite.json()["token"]},
            headers=self.headers(),
        )
        assert accepted.status_code == 200, accepted.text


@pytest.fixture
def register(client: TestClient):  # type: ignore[no-untyped-def]
    def _register(email: str) -> Account:
        response = client.post(
            "/api/v1/auth/dev/register",
            json={"email": email, "password": "correct horse battery", "name": email.split("@")[0]},
        )
        assert response.status_code == 201, response.text
        return Account(client, email, response.json()["token"])

    return _register
