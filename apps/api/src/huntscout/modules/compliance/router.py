"""The rule set, for reading: what each rule covers, what its page says, what is not covered."""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from huntscout.modules.compliance import rules
from huntscout.modules.identity.deps import OrgActor, require_role
from huntscout.modules.identity.policy import Role

router = APIRouter(prefix="/api/v1")

Viewer = Depends(require_role(Role.viewer))

METHOD = (
    "A product is matched by words in its name and category. That is this tool's own "
    "judgement, not the regulator's: words catch some products wrongly and miss others. A "
    "match is a prompt to read the regulator's page. No match is not a clearance."
)


class RuleOut(BaseModel):
    key: str
    label: str
    regulator: str
    source_title: str
    source_url: str
    read_on: date
    applies_to: str
    # Empty when the page that was read gives the scope and not the duty.
    requires: list[str]
    note: str
    # True: a product that matches is not ranked unless the mission allows this kind.
    gate: bool


class GapOut(BaseModel):
    key: str
    label: str
    text: str
    # True when it concerns every product, false when words show which products it concerns.
    every_product: bool


class RuleSetOut(BaseModel):
    version: str
    as_of: date
    method: str
    rules: list[RuleOut]
    gaps: list[GapOut]


def rule_out(rule: rules.Rule) -> RuleOut:
    return RuleOut(
        key=rule.key,
        label=rule.label,
        regulator=rule.regulator,
        source_title=rule.source_title,
        source_url=rule.source_url,
        read_on=rule.read_on,
        applies_to=rule.applies_to,
        requires=list(rule.requires),
        note=rule.note,
        gate=rule.gate,
    )


@router.get("/compliance/rules", response_model=RuleSetOut)
def rule_set(_: OrgActor = Viewer) -> RuleSetOut:
    """The rule set results are checked against today. The same for every workspace."""
    current = rules.CURRENT
    return RuleSetOut(
        version=current.version,
        as_of=current.as_of,
        method=METHOD,
        rules=[rule_out(rule) for rule in current.rules],
        gaps=[
            GapOut(key=gap.key, label=gap.label, text=gap.text, every_product=not gap.words)
            for gap in current.gaps
        ],
    )
