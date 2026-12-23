import re

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from huntscout.core.db import assert_rls_enforced
from huntscout.main import create_app

from .conftest import APP_URL

ANY_ID = "00000000-0000-0000-0000-000000000000"
ORG_ROUTES: list[tuple[str, str, dict[str, str] | None]] = [
    ("GET", "/api/v1/organization", None),
    ("PATCH", "/api/v1/organization", {"name": "Stolen"}),
    ("GET", "/api/v1/members", None),
    ("PATCH", "/api/v1/members/{user_id}", {"role": "viewer"}),
    ("DELETE", "/api/v1/members/{user_id}", None),
    ("GET", "/api/v1/invitations", None),
    ("POST", "/api/v1/invitations", {"email": "x@example.com", "role": "owner"}),
    ("DELETE", "/api/v1/invitations/{invitation_id}", None),
    ("GET", "/api/v1/audit-log", None),
    ("POST", "/api/v1/finance/calculate", {}),
    ("POST", "/api/v1/finance/scenarios", {}),
    ("POST", "/api/v1/finance/sensitivity", {}),
    ("POST", "/api/v1/finance/cashflow", {}),
    ("POST", "/api/v1/finance/risk", {}),
    ("POST", "/api/v1/finance/inventory", {}),
    ("POST", "/api/v1/finance/fees", {}),
    ("GET", "/api/v1/finance/reference", None),
    ("GET", "/api/v1/reference-tables", None),
    ("POST", "/api/v1/reference-tables", {}),
    ("GET", "/api/v1/reference-tables/{table_id}", None),
    ("PUT", "/api/v1/reference-tables/{table_id}", {}),
    ("DELETE", "/api/v1/reference-tables/{table_id}", None),
    ("POST", "/api/v1/reference-tables/{table_id}/verify", None),
    ("POST", "/api/v1/reference-tables/{table_id}/retire", None),
    ("GET", "/api/v1/reference-templates", None),
    ("POST", "/api/v1/reference-templates/{slug}/import", None),
    ("GET", "/api/v1/scenarios", None),
    ("POST", "/api/v1/scenarios", {}),
    ("GET", "/api/v1/scenarios/{scenario_id}", None),
    ("PUT", "/api/v1/scenarios/{scenario_id}", {}),
    ("DELETE", "/api/v1/scenarios/{scenario_id}", None),
    ("GET", "/api/v1/providers", None),
    ("PUT", "/api/v1/providers/{key}/credential", {"values": {}}),
    ("DELETE", "/api/v1/providers/{key}/credential", None),
    ("POST", "/api/v1/providers/{key}/test", None),
    ("GET", "/api/v1/lookups/tariff", None),
    ("GET", "/api/v1/lookups/recalls", None),
    ("GET", "/api/v1/lookups/fx", None),
    ("GET", "/api/v1/lookups/interest", None),
    ("POST", "/api/v1/imports/preview", {}),
    ("POST", "/api/v1/imports", {}),
    ("GET", "/api/v1/imports", None),
    ("GET", "/api/v1/products", None),
    ("POST", "/api/v1/products", {}),
    ("GET", "/api/v1/products/{asin}", None),
    ("PATCH", "/api/v1/products/{asin}", {}),
    ("DELETE", "/api/v1/products/{asin}", None),
    ("POST", "/api/v1/products/{asin}/snapshots", {}),
    ("POST", "/api/v1/products/{asin}/refresh", None),
    ("GET", "/api/v1/amazon/search", None),
    ("GET", "/api/v1/watchlists", None),
    ("POST", "/api/v1/watchlists", {}),
    ("PATCH", "/api/v1/watchlists/{watchlist_id}", {}),
    ("DELETE", "/api/v1/watchlists/{watchlist_id}", None),
    ("PUT", "/api/v1/watchlists/{watchlist_id}/items/{asin}", None),
    ("DELETE", "/api/v1/watchlists/{watchlist_id}/items/{asin}", None),
    ("POST", "/api/v1/missions/estimate", {}),
    ("POST", "/api/v1/missions", {}),
    ("GET", "/api/v1/missions", None),
    ("GET", "/api/v1/missions/{mission_id}", None),
    ("DELETE", "/api/v1/missions/{mission_id}", None),
    ("GET", "/api/v1/runs/{run_id}", None),
    ("GET", "/api/v1/runs/{run_id}/events", None),
    ("POST", "/api/v1/runs/{run_id}/cancel", None),
    ("POST", "/api/v1/runs/{run_id}/resume", None),
    ("POST", "/api/v1/steps/{step_id}/retry", None),
    ("POST", "/api/v1/runs/{run_id}/approvals/{approval_id}", {}),
    ("GET", "/api/v1/runs/{run_id}/opportunities", None),
    ("GET", "/api/v1/runs/{run_id}/report", None),
    ("GET", "/api/v1/runs/{run_id}/report/csv", None),
    ("GET", "/api/v1/opportunities/{opportunity_id}", None),
    ("GET", "/api/v1/opportunities/{opportunity_id}/evidence", None),
    ("GET", "/api/v1/compliance/rules", None),
]
NOT_ORG_SCOPED = {
    "/api/v1/me",
    "/api/v1/organizations",
    "/api/v1/invitations/accept",
    "/api/v1/auth/dev/register",
    "/api/v1/auth/dev/login",
    "/health/live",
    "/health/ready",
}


def test_every_route_is_classified():
    """A new endpoint fails here until it is added to the isolation matrix."""
    covered = {(method, path) for method, path, _ in ORG_ROUTES}
    schema = create_app().openapi()["paths"]
    for path, operations in schema.items():
        if path in NOT_ORG_SCOPED:
            continue
        for method in operations:
            assert (method.upper(), path) in covered, f"{method} {path}"
    hidden = [
        r.path for r in create_app().routes if isinstance(r, APIRoute) and not r.include_in_schema
    ]
    assert hidden == []


@pytest.mark.parametrize("method,path,body", ORG_ROUTES)
def test_outsider_gets_404(client, register, method, path, body):
    alice, mallory = register("alice@example.com"), register("mallory@example.com")
    org_a = alice.create_org("A")
    mallory.create_org("M")
    url = path.replace("{user_id}", alice.user_id()).replace("{slug}", "amazon-us-storage-2026")
    url = url.replace("{asin}", "B000000000")
    url = re.sub(r"\{\w+\}", ANY_ID, url)
    response = client.request(method, url, json=body, headers=mallory.headers(org_a))
    assert response.status_code == 404, response.text


def test_foreign_ids_are_not_reachable_from_own_workspace(client, register):
    alice, mallory = register("alice@example.com"), register("mallory@example.com")
    org_a, org_m = alice.create_org("A"), mallory.create_org("M")
    invitation = client.post(
        "/api/v1/invitations",
        json={"email": "x@example.com", "role": "viewer"},
        headers=alice.headers(org_a),
    ).json()
    for url in (f"/api/v1/members/{alice.user_id()}", f"/api/v1/invitations/{invitation['id']}"):
        assert client.delete(url, headers=mallory.headers(org_m)).status_code == 404
    members = client.get("/api/v1/members", headers=mallory.headers(org_m)).json()
    assert [m["email"] for m in members] == ["mallory@example.com"]


def test_database_enforces_isolation_without_application_filters(client, register):
    alice = register("alice@example.com")
    org_a = alice.create_org("A")
    engine = create_engine(APP_URL)
    assert_rls_enforced(engine)
    tables = (
        "organizations",
        "memberships",
        "invitations",
        "audit_logs",
        "reference_tables",
        "financial_scenarios",
        "provider_connections",
        "provider_calls",
        "provider_cache",
        "products",
        "product_imports",
        "product_snapshots",
        "watchlists",
        "watchlist_items",
        "research_missions",
        "research_runs",
        "run_steps",
        "run_events",
        "run_approvals",
        "strategy_revisions",
        "opportunities",
        "evidence",
    )
    with engine.connect() as conn:
        for table in tables:
            assert conn.execute(text(f"select count(*) from {table}")).scalar_one() == 0
    with engine.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, true)"), {"v": ANY_ID})
        for table in tables:
            assert conn.execute(text(f"select count(*) from {table}")).scalar_one() == 0
        renamed = conn.execute(text("update organizations set name = 'x'"))
        assert renamed.rowcount == 0
        with pytest.raises(DBAPIError, match="row-level security"):
            conn.execute(
                text("insert into memberships (org_id, user_id, role) values (:o, :u, 'owner')"),
                {"o": org_a, "u": alice.user_id()},
            )
    engine.dispose()


# Tables that carry a workspace id but are read across workspaces on purpose. Each holds
# identifiers only, and a test of its own pins down its columns.
NOT_ROW_SECURED = {"run_queue"}


def test_every_table_with_a_workspace_id_enforces_row_level_security(admin_engine):
    """A new tenant table fails here until its row-level security is switched on and forced."""
    with admin_engine.connect() as conn:
        rows = conn.execute(
            text(
                "select c.relname, c.relrowsecurity and c.relforcerowsecurity"
                " from pg_class c join pg_namespace n on n.oid = c.relnamespace"
                " join pg_attribute a on a.attrelid = c.oid and a.attname = 'org_id'"
                " where n.nspname = 'public' and c.relkind = 'r' and not a.attisdropped"
            )
        ).all()
    assert len(rows) > 15
    unsecured = {name for name, secured in rows if not secured}
    assert unsecured == NOT_ROW_SECURED


def test_audit_log_is_append_only(client, register):
    alice = register("alice@example.com")
    org = alice.create_org()
    engine = create_engine(APP_URL)
    with engine.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, true)"), {"v": org})
        with pytest.raises(DBAPIError, match="permission denied"):
            conn.execute(text("delete from audit_logs"))
    engine.dispose()


def test_superuser_connection_is_refused(admin_engine):
    with pytest.raises(RuntimeError, match="bypasses row-level security"):
        assert_rls_enforced(admin_engine)
