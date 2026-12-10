from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import text

from huntscout.core.config import Settings


def test_register_login_and_create_workspace(client, register):
    alice = register("alice@example.com")
    org_id = alice.create_org("Alice Goods")
    me = client.get("/api/v1/me", headers=alice.headers()).json()
    assert me["memberships"] == [
        {"organization": {"id": org_id, "name": "Alice Goods"}, "role": "owner"}
    ]
    login = client.post(
        "/api/v1/auth/dev/login",
        json={"email": "ALICE@example.com", "password": "correct horse battery"},
    )
    assert login.status_code == 200


def test_duplicate_email_and_weak_password_are_rejected(client, register):
    register("alice@example.com")
    again = client.post(
        "/api/v1/auth/dev/register",
        json={"email": "alice@example.com", "password": "correct horse battery", "name": "A"},
    )
    assert again.status_code == 409
    weak = client.post(
        "/api/v1/auth/dev/register",
        json={"email": "b@example.com", "password": "short", "name": "B"},
    )
    assert weak.status_code == 422
    assert "short" not in weak.text


def test_failed_logins_are_limited(client, register):
    register("alice@example.com")
    body = {"email": "alice@example.com", "password": "wrong password"}
    codes = [client.post("/api/v1/auth/dev/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


@pytest.mark.parametrize(
    "claims,secret",
    [
        ({"exp_hours": 1}, "another-secret-that-is-long-enough-000000"),
        ({"exp_hours": -1}, "test-only-secret-that-is-long-enough-0000"),
    ],
)
def test_forged_or_expired_tokens_are_rejected(client, claims, secret):
    token = jwt.encode(
        {
            "iss": "huntscout-dev",
            "aud": "huntscout-api",
            "sub": "dev|x",
            "email": "x@example.com",
            "exp": datetime.now(UTC) + timedelta(hours=claims["exp_hours"]),
        },
        secret,
        algorithm="HS256",
    )
    response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert client.get("/api/v1/me").status_code == 401


def test_dev_auth_is_refused_in_production():
    with pytest.raises(ValidationError, match="not allowed in production"):
        Settings(env="production", auth_mode="dev", database_url="x", dev_jwt_secret="s" * 40)


def test_role_rules(client, register):
    owner, admin, viewer = (register(f"{n}@example.com") for n in ("owner", "admin", "viewer"))
    org = owner.create_org()
    admin.join(owner, org, "admin")
    viewer.join(owner, org, "viewer")

    def patch(actor, target, role):
        return client.patch(
            f"/api/v1/members/{target.user_id()}", json={"role": role}, headers=actor.headers(org)
        ).status_code

    assert patch(viewer, viewer, "owner") == 403
    assert patch(admin, admin, "owner") == 403
    assert patch(admin, owner, "viewer") == 403
    assert patch(admin, viewer, "admin") == 403
    assert patch(admin, viewer, "researcher") == 204
    assert patch(owner, owner, "admin") == 409
    assert patch(owner, admin, "owner") == 204
    assert patch(owner, owner, "admin") == 204


def test_last_owner_cannot_leave_but_members_can(client, register):
    owner, viewer = register("owner@example.com"), register("viewer@example.com")
    org = owner.create_org()
    viewer.join(owner, org, "viewer")
    own = client.delete(f"/api/v1/members/{owner.user_id()}", headers=owner.headers(org))
    assert own.status_code == 409
    left = client.delete(f"/api/v1/members/{viewer.user_id()}", headers=viewer.headers(org))
    assert left.status_code == 204
    assert client.get("/api/v1/organization", headers=viewer.headers(org)).status_code == 404


def test_invitation_is_bound_to_email_single_use_and_revocable(client, register, admin_engine):
    owner = register("owner@example.com")
    invitee, thief = register("new@example.com"), register("thief@example.com")
    org = owner.create_org()

    def invite():
        return client.post(
            "/api/v1/invitations",
            json={"email": "new@example.com", "role": "researcher"},
            headers=owner.headers(org),
        ).json()

    def accept(account, token):
        return client.post(
            "/api/v1/invitations/accept",
            json={"org_id": org, "token": token},
            headers=account.headers(),
        ).status_code

    revoked = invite()
    client.delete(f"/api/v1/invitations/{revoked['id']}", headers=owner.headers(org))
    assert accept(invitee, revoked["token"]) == 404

    expired = invite()
    with admin_engine.begin() as conn:
        conn.execute(
            text("update invitations set expires_at = now() - interval '1 day' where id = :i"),
            {"i": expired["id"]},
        )
    assert accept(invitee, expired["token"]) == 404

    good = invite()
    assert accept(thief, good["token"]) == 404
    assert accept(invitee, good["token"]) == 200
    assert accept(invitee, good["token"]) == 404
    actions = [
        row["action"] for row in client.get("/api/v1/audit-log", headers=owner.headers(org)).json()
    ]
    assert "invitation.accepted" in actions
