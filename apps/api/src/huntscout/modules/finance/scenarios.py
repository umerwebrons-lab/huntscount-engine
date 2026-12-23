"""Scenario drivers applied to a base case."""

from decimal import Decimal

from huntscout.modules.finance.money import ONE, ZERO, clamp, exact
from huntscout.modules.finance.schema import Ads, CalcInput, Drivers, DutyComponent

_MIN_PRICE = Decimal("0.01")


def total_duty_rate(inp: CalcInput) -> Decimal:
    return sum((c.rate for c in inp.duty.stack()), ZERO)


@exact
def apply(inp: CalcInput, d: Drivers) -> CalcInput:
    """Returns the inputs with the drivers applied. Values are derived, so not re-validated."""
    ship, unit = inp.shipment, inp.unit
    freight = ONE + d.freight_pct
    update: dict[str, object] = {
        "price": max(_MIN_PRICE, inp.price * (ONE + d.price_pct)),
        "unit": unit.model_copy(
            update={"manufacturing": unit.manufacturing * (ONE + d.manufacturing_pct)}
        ),
        "shipment": ship.model_copy(
            update={
                "freight_insurance": ship.freight_insurance * freight,
                "freight": ship.freight * freight,
                "insurance": ship.insurance * freight,
            }
        ),
        "ads": Ads.model_construct(
            tacos=clamp(inp.ads.effective_tacos() + d.tacos_points, ZERO, ONE),
            acos=None,
            ad_share=None,
        ),
        "returns": inp.returns.model_copy(
            update={"rate": clamp(inp.returns.rate + d.return_points, ZERO, ONE)}
        ),
    }
    if d.duty_points:
        change = max(d.duty_points, -total_duty_rate(inp))
        extra = DutyComponent.model_construct(kind="other", label="Scenario duty", rate=change)
        update["duty"] = inp.duty.model_copy(
            update={"ad_valorem_rate": None, "components": (*inp.duty.stack(), extra)}
        )
    if inp.period is not None:
        update["period"] = inp.period.model_copy(
            update={"units": inp.period.units * (ONE + d.volume_pct)}
        )
    return inp.model_copy(update=update)
