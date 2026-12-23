"""Profit Lab: stateless calculations, saved scenarios and the reference tables behind them."""

from datetime import date, datetime
from typing import Annotated, Any, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select

from huntscout.core.errors import not_found
from huntscout.modules.finance import ENGINE_VERSION, cashflow, inventory, risk, sensitivity
from huntscout.modules.finance import present as p
from huntscout.modules.finance.cashflow import CashflowParams
from huntscout.modules.finance.engine import calculate
from huntscout.modules.finance.money import Number, rate4
from huntscout.modules.finance.scenarios import apply
from huntscout.modules.finance.schema import CalcInput, DriverName, Drivers, Model, ScenarioSet
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.deps import OrgActor, require_role
from huntscout.modules.identity.policy import Role
from huntscout.modules.profitlab import reference
from huntscout.modules.profitlab.models import FinancialScenario

router = APIRouter(prefix="/api/v1")

Viewer = Depends(require_role(Role.viewer))
Researcher = Depends(require_role(Role.researcher))
Admin = Depends(require_role(Role.admin))
CASES = ("conservative", "base", "optimistic")


@router.post("/finance/calculate", response_model=p.UnitOut)
def finance_calculate(body: CalcInput, _: OrgActor = Viewer) -> p.UnitOut:
    return p.unit_out(body, calculate(body))


class ScenariosIn(Model):
    input: CalcInput
    scenarios: ScenarioSet = ScenarioSet()


class ScenariosOut(BaseModel):
    conservative: p.UnitOut
    base: p.UnitOut
    optimistic: p.UnitOut


@router.post("/finance/scenarios", response_model=ScenariosOut)
def finance_scenarios(body: ScenariosIn, _: OrgActor = Viewer) -> ScenariosOut:
    results = {}
    for case in CASES:
        changed = apply(body.input, getattr(body.scenarios, case))
        results[case] = p.unit_out(changed, calculate(changed))
    return ScenariosOut(**results)


class GridIn(Model):
    x: DriverName
    x_values: tuple[Number, ...] = Field(min_length=1, max_length=15)
    y: DriverName
    y_values: tuple[Number, ...] = Field(min_length=1, max_length=15)

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.x == self.y:
            raise ValueError("x and y must be different drivers")
        for name, values in ((self.x, self.x_values), (self.y, self.y_values)):
            for value in values:
                Drivers.model_validate({name: value})
        return self


class SensitivityIn(Model):
    input: CalcInput
    scenarios: ScenarioSet = ScenarioSet()
    grid: GridIn | None = None


class GridOut(BaseModel):
    x: str
    y: str
    x_values: list[str]
    y_values: list[str]
    cells: list[list[p.CellOut]]


class SensitivityOut(BaseModel):
    engine_version: str
    tornado: list[p.BarOut]
    crossings: list[p.CrossingOut]
    grid: GridOut | None


@router.post("/finance/sensitivity", response_model=SensitivityOut)
def finance_sensitivity(body: SensitivityIn, _: OrgActor = Viewer) -> SensitivityOut:
    grid = None
    if body.grid is not None:
        g = body.grid
        cells = sensitivity.grid(body.input, g.x, g.x_values, g.y, g.y_values)
        grid = GridOut(
            x=g.x,
            y=g.y,
            x_values=[rate4(v) for v in g.x_values],
            y_values=[rate4(v) for v in g.y_values],
            cells=[[p.cell_out(cell) for cell in row] for row in cells],
        )
    bars = sensitivity.tornado(body.input, body.scenarios.conservative, body.scenarios.optimistic)
    return SensitivityOut(
        engine_version=ENGINE_VERSION,
        tornado=[p.bar_out(bar) for bar in bars],
        crossings=[p.crossing_out(c) for c in sensitivity.crossings(body.input)],
        grid=grid,
    )


class CashflowIn(Model):
    flow: cashflow.CashflowInput
    scenarios: ScenarioSet = ScenarioSet()


class CashflowCases(BaseModel):
    engine_version: str
    conservative: p.CashflowOut
    base: p.CashflowOut
    optimistic: p.CashflowOut
    budget_gate: p.BudgetGateOut | None


@router.post("/finance/cashflow", response_model=CashflowCases)
def finance_cashflow(body: CashflowIn, _: OrgActor = Viewer) -> CashflowCases:
    results = {case: cashflow.simulate(body.flow, getattr(body.scenarios, case)) for case in CASES}
    gate = cashflow.budget_gate(body.flow, results["conservative"])
    return CashflowCases(
        engine_version=ENGINE_VERSION,
        conservative=p.cashflow_out(results["conservative"]),
        base=p.cashflow_out(results["base"]),
        optimistic=p.cashflow_out(results["optimistic"]),
        budget_gate=p.budget_gate_out(gate) if gate else None,
    )


@router.post("/finance/risk", response_model=p.RiskOut)
def finance_risk(body: risk.RiskInput, _: OrgActor = Viewer) -> p.RiskOut:
    return p.risk_out(risk.run(body))


@router.post("/finance/inventory", response_model=p.InventoryOut)
def finance_inventory(body: inventory.InventoryInput, _: OrgActor = Viewer) -> p.InventoryOut:
    return p.inventory_out(inventory.plan(body))


@router.post("/finance/fees", response_model=reference.FeesOut)
def finance_fees(body: reference.FeesIn, actor: OrgActor = Viewer) -> reference.FeesOut:
    return reference.estimate_fees(actor, body)


@router.get("/finance/reference", response_model=reference.ReferenceOut)
def finance_reference(
    as_of: date | None = None, actor: OrgActor = Viewer
) -> reference.ReferenceOut:
    return reference.reference(actor, as_of)


@router.get("/reference-tables", response_model=list[reference.TableOut])
def list_reference_tables(
    kind: reference.Kind | None = Query(None), actor: OrgActor = Viewer
) -> Any:
    return reference.list_tables(actor, kind)


@router.post("/reference-tables", response_model=reference.TableDetail, status_code=201)
def create_reference_table(body: reference.TableIn, actor: OrgActor = Admin) -> Any:
    return reference.create(actor, body)


@router.get("/reference-tables/{table_id}", response_model=reference.TableDetail)
def get_reference_table(table_id: UUID, actor: OrgActor = Viewer) -> Any:
    return reference.get(actor, table_id)


@router.put("/reference-tables/{table_id}", response_model=reference.TableDetail)
def update_reference_table(table_id: UUID, body: reference.TableIn, actor: OrgActor = Admin) -> Any:
    return reference.update(actor, table_id, body)


@router.delete("/reference-tables/{table_id}", status_code=204)
def delete_reference_table(table_id: UUID, actor: OrgActor = Admin) -> Response:
    reference.delete(actor, table_id)
    return Response(status_code=204)


@router.post("/reference-tables/{table_id}/verify", response_model=reference.TableDetail)
def verify_reference_table(table_id: UUID, actor: OrgActor = Admin) -> Any:
    return reference.verify(actor, table_id)


@router.post("/reference-tables/{table_id}/retire", response_model=reference.TableDetail)
def retire_reference_table(table_id: UUID, actor: OrgActor = Admin) -> Any:
    return reference.retire(actor, table_id)


@router.get("/reference-templates", response_model=list[reference.TemplateOut])
def list_reference_templates(_: OrgActor = Viewer) -> list[reference.TemplateOut]:
    return reference.template_list()


@router.post(
    "/reference-templates/{slug}/import", response_model=reference.TableDetail, status_code=201
)
def import_reference_template(slug: str, actor: OrgActor = Admin) -> Any:
    return reference.import_template(actor, slug)


FormValue = Annotated[str, Field(max_length=500)]


class LabState(Model):
    """Everything on the Profit Lab screen, so a saved scenario reopens exactly as it was."""

    calc: CalcInput
    scenarios: ScenarioSet = ScenarioSet()
    cashflow: CashflowParams | None = None
    # Screen-only fields (product name, dimensions, notes). They never reach the engine.
    form: dict[Annotated[str, Field(max_length=40)], FormValue] = Field(
        default_factory=dict, max_length=40
    )


class ScenarioIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]
    state: LabState


class ScenarioSummary(BaseModel):
    id: UUID
    name: str
    engine_version: str
    fee_table_version: str | None
    tariff_set_version: str | None
    price: str
    landed_unit_cost: str
    contribution_after_ad: str
    margin_after_ad: str
    updated_at: datetime


class ScenarioOut(ScenarioSummary):
    state: LabState | None
    # Set when the stored inputs no longer fit the current engine's input format.
    state_error: str | None = None
    outputs: p.UnitOut


def _summary(row: FinancialScenario) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "engine_version": row.engine_version,
        "fee_table_version": row.fee_table_version,
        "tariff_set_version": row.tariff_set_version,
        "updated_at": row.updated_at,
        **{
            key: row.outputs[key]
            for key in ("price", "landed_unit_cost", "contribution_after_ad", "margin_after_ad")
        },
    }


def _detail(row: FinancialScenario) -> ScenarioOut:
    state, error = None, None
    try:
        state = LabState.model_validate(row.inputs)
    except ValidationError:
        error = "These inputs were saved by an older version and cannot be reopened for editing."
    return ScenarioOut(
        **_summary(row), state=state, state_error=error, outputs=p.UnitOut(**row.outputs)
    )


def _scenario(actor: OrgActor, scenario_id: UUID) -> FinancialScenario:
    row = actor.session.scalar(
        select(FinancialScenario).where(
            FinancialScenario.id == scenario_id, FinancialScenario.org_id == actor.org_id
        )
    )
    if row is None:
        raise not_found()
    return row


def _store(row: FinancialScenario, body: ScenarioIn) -> None:
    calc = body.state.calc
    row.name = body.name
    row.inputs = body.state.model_dump(mode="json")
    # The results are stored with the engine version that produced them.
    row.outputs = p.unit_out(calc, calculate(calc)).model_dump(mode="json")
    row.engine_version = ENGINE_VERSION
    row.fee_table_version = calc.fee_table_version
    row.tariff_set_version = calc.tariff_set_version


@router.get("/scenarios", response_model=list[ScenarioSummary])
def list_scenarios(actor: OrgActor = Viewer) -> Any:
    rows = actor.session.scalars(
        select(FinancialScenario)
        .where(FinancialScenario.org_id == actor.org_id)
        .order_by(FinancialScenario.updated_at.desc())
        .limit(200)
    )
    return [_summary(row) for row in rows]


@router.post("/scenarios", response_model=ScenarioOut, status_code=201)
def create_scenario(body: ScenarioIn, actor: OrgActor = Researcher) -> ScenarioOut:
    row = FinancialScenario(org_id=actor.org_id, created_by=actor.user.id)
    _store(row, body)
    actor.session.add(row)
    actor.session.flush()
    actor.session.refresh(row)
    identity.audit(actor.session, actor.org_id, actor.user.id, "scenario.created", str(row.id))
    return _detail(row)


@router.get("/scenarios/{scenario_id}", response_model=ScenarioOut)
def get_scenario(scenario_id: UUID, actor: OrgActor = Viewer) -> ScenarioOut:
    return _detail(_scenario(actor, scenario_id))


@router.put("/scenarios/{scenario_id}", response_model=ScenarioOut)
def update_scenario(
    scenario_id: UUID, body: ScenarioIn, actor: OrgActor = Researcher
) -> ScenarioOut:
    row = _scenario(actor, scenario_id)
    _store(row, body)
    actor.session.flush()
    actor.session.refresh(row)
    return _detail(row)


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: UUID, actor: OrgActor = Researcher) -> Response:
    row = _scenario(actor, scenario_id)
    identity.audit(actor.session, actor.org_id, actor.user.id, "scenario.deleted", str(row.id))
    actor.session.delete(row)
    return Response(status_code=204)
