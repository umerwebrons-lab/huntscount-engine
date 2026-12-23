"""Profit Lab endpoints: calculations, reference tables, fee lookups and saved scenarios."""

import pytest
from sqlalchemy import create_engine, text

from .conftest import APP_URL
from .test_finance import GOLDEN

API = "/api/v1"
PACKAGE = {"length_in": "10", "width_in": "6", "height_in": "2", "weight_lb": "1.2"}
TEMPLATES = [
    "amazon-us-fba-fulfilment-2026-peak",
    "amazon-us-fba-fulfilment-2027-a",
    "amazon-us-fba-fulfilment-2027-b",
    "amazon-us-referral-2026-12",
    "amazon-us-storage-2026",
    "amazon-us-storage-2027",
]


@pytest.fixture
def team(client, register):
    """An owner, a researcher and a viewer in one workspace."""
    owner, researcher, viewer = (
        register(f"{name}@example.com") for name in ("olive", "rita", "vera")
    )
    org = owner.create_org("Lab")
    researcher.join(owner, org, "researcher")
    viewer.join(owner, org, "viewer")
    return client, org, owner, researcher, viewer


def post(client, account, org, path, body=None):
    return client.post(f"{API}/{path}", json=body, headers=account.headers(org))


def test_calculate_returns_the_golden_example_for_any_member(team):
    client, org, _, _, viewer = team
    response = post(client, viewer, org, "finance/calculate", GOLDEN)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["landed_unit_cost"] == "9.68"
    assert body["contribution_after_ad"] == "5.71"
    assert body["margin_after_ad"] == "0.1905"
    assert body["breakeven_units"] == 525
    assert body["engine_version"] == "1.0.0"
    assert [line["key"] for line in body["breakdown"]][0] == "price"
    assert client.post(f"{API}/finance/calculate", json=GOLDEN).status_code == 401


def test_calculate_refuses_floats_and_names_the_field(team):
    client, org, owner, _, _ = team
    response = post(client, owner, org, "finance/calculate", {**GOLDEN, "price": 29.99})
    assert response.status_code == 422
    error = response.json()["errors"][0]
    assert error["field"] == "price"
    assert "strings" in error["message"]


def test_scenarios_sensitivity_cashflow_risk_and_inventory(team):
    client, org, _, _, viewer = team
    with_period = {**GOLDEN, "period": {"units": "300", "fixed_operating": "500"}}

    cases = post(client, viewer, org, "finance/scenarios", {"input": GOLDEN}).json()
    margins = [float(cases[c]["margin_after_ad"]) for c in ("conservative", "base", "optimistic")]
    assert margins == sorted(margins) and margins[1] == 0.1905
    custom = post(
        client,
        viewer,
        org,
        "finance/scenarios",
        {"input": GOLDEN, "scenarios": {"conservative": {"price_pct": "-0.5"}}},
    ).json()
    assert custom["conservative"]["price"] == "15.00"

    grid = {
        "x": "price_pct",
        "x_values": ["-0.1", "0", "0.1"],
        "y": "tacos_points",
        "y_values": ["0", "0.05"],
    }
    sens = post(client, viewer, org, "finance/sensitivity", {"input": with_period, "grid": grid})
    assert sens.status_code == 200, sens.text
    body = sens.json()
    assert len(body["tornado"]) == 7 and body["tornado"][0]["driver"] == "volume_pct"
    assert {c["driver"] for c in body["crossings"]} >= {"price_pct", "tacos_points"}
    assert body["grid"]["cells"][0][1]["cm2"] == "5.71"
    same_driver = {**grid, "y": "price_pct"}
    bad = post(client, viewer, org, "finance/sensitivity", {"input": GOLDEN, "grid": same_driver})
    assert bad.status_code == 422
    out_of_range = {**grid, "y_values": ["5"]}
    bad = post(client, viewer, org, "finance/sensitivity", {"input": GOLDEN, "grid": out_of_range})
    assert bad.status_code == 422

    flow = {"calc": GOLDEN, "units_per_period": "300", "available_capital": "16000"}
    cash = post(client, viewer, org, "finance/cashflow", {"flow": flow})
    assert cash.status_code == 200, cash.text
    body = cash.json()
    assert len(body["base"]["rows"]) == 12
    assert float(body["conservative"]["peak_capital"]) > float(body["base"]["peak_capital"])
    assert body["budget_gate"]["limit"] == "13600.00"
    assert body["budget_gate"]["passes"] is (float(body["conservative"]["peak_capital"]) <= 13600)

    risk_body = {"calc": with_period, "iterations": 200, "seed": 3, "cashflow": flow}
    first = post(client, viewer, org, "finance/risk", risk_body)
    assert first.status_code == 200, first.text
    assert first.json() == post(client, viewer, org, "finance/risk", risk_body).json()
    assert 0 <= float(first.json()["probability_of_loss"]) <= 1
    assert first.json()["capital"]["iterations"] == 200

    stock = post(
        client,
        viewer,
        org,
        "finance/inventory",
        {"daily_demand": "10", "demand_std": "3", "lead_time_days": "45", "service_level": "0.95"},
    )
    assert stock.status_code == 200, stock.text
    assert stock.json()["z"] == "1.6449"
    assert stock.json()["reorder_point"] == "483.10"


def test_fees_are_missing_until_a_table_exists_then_come_from_it(team):
    client, org, owner, researcher, viewer = team
    request = {"package": PACKAGE, "price": "25", "category": "home_kitchen", "as_of": "2026-12-23"}

    empty = post(client, viewer, org, "finance/fees", request).json()
    assert empty["fulfilment"] is None and empty["referral"] is None and empty["storage"] is None
    assert "No fulfilment fee table covers 2026-12-23" in empty["fulfilment_unavailable"]
    reference = client.get(f"{API}/finance/reference", headers=viewer.headers(org)).json()
    assert reference["templates_available"] == 6 and reference["tables"] == []

    listed = client.get(f"{API}/reference-templates", headers=viewer.headers(org)).json()
    assert [t["slug"] for t in listed] == TEMPLATES
    assert all(t["source_url"].startswith("https://sellercentral.amazon.com/") for t in listed)

    # Only an admin may add reference data.
    slug = TEMPLATES[0]
    assert post(client, researcher, org, f"reference-templates/{slug}/import").status_code == 403
    assert post(client, owner, org, "reference-templates/nope/import").status_code == 404
    tables = {}
    for slug in TEMPLATES:
        created = post(client, owner, org, f"reference-templates/{slug}/import")
        assert created.status_code == 201, created.text
        assert created.json()["status"] == "draft"
        tables[slug] = created.json()["id"]
    again = post(client, owner, org, f"reference-templates/{TEMPLATES[0]}/import")
    assert again.status_code == 409 and again.json()["code"] == "version_exists"

    # Draft tables answer, but flagged as assumptions.
    drafted = post(client, viewer, org, "finance/fees", request).json()
    assert drafted["fulfilment"]["size_tier"] == "large_standard"
    assert drafted["fulfilment"]["shipping_weight_lb"] == "1.2000"
    # Peak rate 5.34 for 1 to 1.25 lb at $10 to $50, plus the 3.5% surcharge.
    assert drafted["fulfilment"]["fee"] == "5.5269"
    assert drafted["fulfilment"]["table"]["version"] == "2026-peak"
    assert drafted["fulfilment"]["data_class"] == "assumption"
    assert drafted["referral"]["fee"] == "3.7500" and drafted["referral"]["minimum"] == "0.30"
    assert drafted["referral"]["tiers"] == [{"up_to": None, "rate": "0.1500"}]
    # 120 cubic inches at the October to December rate of 2.40 per cubic foot.
    assert drafted["storage"]["per_unit"] == "0.1667"
    assert [w["code"] for w in drafted["warnings"]] == ["table_unconfirmed"] * 3

    for slug in ("amazon-us-fba-fulfilment-2026-peak", "amazon-us-referral-2026-12"):
        verified = post(client, owner, org, f"reference-tables/{tables[slug]}/verify")
        assert verified.status_code == 200 and verified.json()["status"] == "verified"
    confirmed = post(client, viewer, org, "finance/fees", request).json()
    assert confirmed["fulfilment"]["data_class"] == "observed"
    assert confirmed["referral"]["data_class"] == "observed"
    assert [w["code"] for w in confirmed["warnings"]] == ["table_unconfirmed"]

    # A later date picks the tables in force then.
    later = post(client, viewer, org, "finance/fees", {**request, "as_of": "2027-03-01"}).json()
    assert later["fulfilment"]["table"]["version"] == "2027-b"
    assert later["fulfilment"]["fee"] == "5.3717"
    assert later["storage"]["table"]["version"] == "2027"
    assert later["storage"]["per_unit"] == "0.0542"
    gap = post(client, viewer, org, "finance/fees", {**request, "as_of": "2025-01-01"}).json()
    assert gap["fulfilment"] is None and gap["storage"] is None

    apparel = post(
        client,
        viewer,
        org,
        "finance/fees",
        {**request, "product_type": "apparel", "category": "clothing_accessories"},
    ).json()
    assert apparel["fulfilment"]["fee"] == "6.4584"
    # Clothing: 17% of the whole price above $20.
    assert apparel["referral"]["fee"] == "4.2500" and apparel["referral"]["tier_basis"] == "whole"
    unknown = post(client, viewer, org, "finance/fees", {**request, "category": "nope"}).json()
    assert unknown["referral"] is None and "no such category" in unknown["referral_unavailable"]
    no_category = post(client, viewer, org, "finance/fees", {"package": PACKAGE, "price": "25"})
    assert "Choose a fee category" in no_category.json()["referral_unavailable"]

    reference = client.get(
        f"{API}/finance/reference?as_of=2026-12-23", headers=viewer.headers(org)
    ).json()
    assert {t["kind"] for t in reference["tables"]} == {"fba_fulfilment", "referral", "storage"}
    assert {"key": "home_kitchen", "label": "Home and Kitchen"} in reference["categories"]
    assert reference["product_types"] == ["apparel", "standard"]
    assert reference["customs"] is None and reference["templates_available"] == 0


def tariff_table(**changes):
    return {
        "kind": "tariff_set",
        "name": "Customs fees",
        "version": "fy-test",
        "effective_from": "2026-10-01",
        "source_url": "https://www.cbp.gov/trade/basic-import-export/user-fees",
        "data": {
            "mpf_rate": "0.003464",
            "mpf_min": "30.00",
            "mpf_max": "600.00",
            "hmf_rate": "0.00125",
            "programmes": [
                {
                    "key": "example",
                    "label": "Example",
                    "kind": "section_301",
                    "rate": "0.25",
                    "countries": ["CN"],
                }
            ],
        },
        **changes,
    }


def test_reference_table_lifecycle(team):
    client, org, owner, researcher, viewer = team
    assert post(client, researcher, org, "reference-tables", tariff_table()).status_code == 403
    bad = post(
        client,
        owner,
        org,
        "reference-tables",
        tariff_table(data={"mpf_rate": "2", "mpf_min": "1", "mpf_max": "2", "hmf_rate": "0"}),
    )
    assert bad.status_code == 422
    no_source = post(client, owner, org, "reference-tables", tariff_table(source_url="n/a"))
    assert no_source.status_code == 422
    backwards = post(
        client, owner, org, "reference-tables", tariff_table(effective_to="2026-01-01")
    )
    assert backwards.status_code == 422

    created = post(client, owner, org, "reference-tables", tariff_table())
    assert created.status_code == 201, created.text
    table_id = created.json()["id"]
    assert created.json()["data"]["programmes"][0]["rate"] == "0.25"
    url = f"{API}/reference-tables/{table_id}"

    changed = tariff_table(name="Customs fees FY", note="checked the minimum")
    changed["data"]["mpf_min"] = "33.58"
    updated = client.put(url, json=changed, headers=owner.headers(org))
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["mpf_min"] == "33.58"
    wrong_kind = client.put(
        url,
        json={
            **changed,
            "kind": "storage",
            "data": {"rates": [{"months": [1], "per_cubic_foot": "1"}]},
        },
        headers=owner.headers(org),
    )
    assert wrong_kind.status_code == 409
    assert client.put(url, json=changed, headers=researcher.headers(org)).status_code == 403

    listed = client.get(f"{API}/reference-tables?kind=tariff_set", headers=viewer.headers(org))
    assert [t["id"] for t in listed.json()] == [table_id] and "data" not in listed.json()[0]
    assert client.get(url, headers=viewer.headers(org)).json()["note"] == "checked the minimum"

    assert post(client, owner, org, f"reference-tables/{table_id}/retire").status_code == 409
    assert post(client, owner, org, f"reference-tables/{table_id}/verify").status_code == 200
    # A confirmed table is fixed: a change means a new version.
    assert client.put(url, json=changed, headers=owner.headers(org)).status_code == 409
    assert client.delete(url, headers=owner.headers(org)).status_code == 409
    assert post(client, owner, org, f"reference-tables/{table_id}/verify").status_code == 409

    reference = client.get(
        f"{API}/finance/reference?as_of=2026-12-01", headers=viewer.headers(org)
    ).json()
    assert reference["customs"]["mpf_min"] == "33.58"
    assert reference["customs"]["data_class"] == "observed"
    assert reference["customs"]["programmes"][0]["countries"] == ["CN"]

    assert post(client, owner, org, f"reference-tables/{table_id}/retire").status_code == 200
    after = client.get(f"{API}/finance/reference?as_of=2026-12-01", headers=viewer.headers(org))
    assert after.json()["customs"] is None

    draft = post(client, owner, org, "reference-tables", tariff_table(version="fy-2")).json()
    assert (
        client.delete(
            f"{API}/reference-tables/{draft['id']}", headers=owner.headers(org)
        ).status_code
        == 204
    )
    actions = [
        entry["action"]
        for entry in client.get(f"{API}/audit-log", headers=owner.headers(org)).json()
        if entry["action"].startswith("reference_table")
    ]
    assert sorted(actions) == sorted(
        [
            "reference_table.created",
            "reference_table.updated",
            "reference_table.verified",
            "reference_table.retired",
            "reference_table.created",
            "reference_table.deleted",
        ]
    )


def state(**calc_changes):
    return {
        "calc": {**GOLDEN, **calc_changes},
        "cashflow": {"units_per_period": "300", "horizon": 12},
        "form": {"product": "Silicone spatula set", "length_in": "10"},
    }


def test_saved_scenarios(team):
    client, org, owner, researcher, viewer = team
    body = {"name": "Spatula base case", "state": state(fee_table_version="2026-peak")}
    assert post(client, viewer, org, "scenarios", body).status_code == 403
    created = post(client, researcher, org, "scenarios", body)
    assert created.status_code == 201, created.text
    saved = created.json()
    assert saved["outputs"]["contribution_after_ad"] == "5.71"
    assert saved["fee_table_version"] == "2026-peak" and saved["engine_version"] == "1.0.0"
    assert saved["state"]["form"]["product"] == "Silicone spatula set"
    assert saved["state"]["cashflow"]["units_per_period"] == "300"
    assert saved["state"]["calc"]["price"] == "29.99"
    url = f"{API}/scenarios/{saved['id']}"

    listed = client.get(f"{API}/scenarios", headers=viewer.headers(org)).json()
    assert [(s["name"], s["margin_after_ad"]) for s in listed] == [("Spatula base case", "0.1905")]
    assert client.get(url, headers=viewer.headers(org)).json()["state"] == saved["state"]

    cheaper = {"name": "Spatula at 24.99", "state": state(price="24.99")}
    assert client.put(url, json=cheaper, headers=viewer.headers(org)).status_code == 403
    updated = client.put(url, json=cheaper, headers=researcher.headers(org))
    assert updated.status_code == 200, updated.text
    assert updated.json()["price"] == "24.99" and updated.json()["name"] == "Spatula at 24.99"
    assert updated.json()["updated_at"] >= saved["updated_at"]

    invalid = {"name": "x", "state": {"calc": {**GOLDEN, "price": "-1"}}}
    assert post(client, researcher, org, "scenarios", invalid).status_code == 422
    assert client.delete(url, headers=viewer.headers(org)).status_code == 403
    assert client.delete(url, headers=researcher.headers(org)).status_code == 204
    assert client.get(url, headers=owner.headers(org)).status_code == 404


def test_another_workspace_cannot_reach_tables_or_scenarios(team, register):
    client, org, owner, researcher, _ = team
    table = post(client, owner, org, "reference-tables", tariff_table()).json()
    scenario = post(client, researcher, org, "scenarios", {"name": "A", "state": state()}).json()

    mallory = register("mallory@example.com")
    other = mallory.create_org("Other")
    headers = mallory.headers(other)
    for url in (f"{API}/reference-tables/{table['id']}", f"{API}/scenarios/{scenario['id']}"):
        assert client.get(url, headers=headers).status_code == 404
        assert client.delete(url, headers=headers).status_code == 404
    assert (
        client.post(f"{API}/reference-tables/{table['id']}/verify", headers=headers).status_code
        == 404
    )
    assert client.get(f"{API}/reference-tables", headers=headers).json() == []
    assert client.get(f"{API}/scenarios", headers=headers).json() == []
    # The same version in another workspace is not a conflict.
    assert (
        client.post(f"{API}/reference-tables", json=tariff_table(), headers=headers).status_code
        == 201
    )

    engine = create_engine(APP_URL)
    with engine.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, true)"), {"v": other})
        assert conn.execute(text("select count(*) from financial_scenarios")).scalar_one() == 0
        assert conn.execute(text("select count(*) from reference_tables")).scalar_one() == 1
        moved = conn.execute(text("update financial_scenarios set name = 'stolen'"))
        assert moved.rowcount == 0
    engine.dispose()
