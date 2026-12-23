"""Data sources: their honest status, credentials, live checks, and the free lookups."""

from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from huntscout.core.config import Settings, get_settings
from huntscout.core.errors import AppError
from huntscout.modules.identity.deps import OrgActor, require_role
from huntscout.modules.identity.policy import Role
from huntscout.modules.providers import service
from huntscout.modules.providers.connectors import cpsc, frankfurter, usitc, wikimedia
from huntscout.modules.providers.registry import BY_KEY

router = APIRouter(prefix="/api/v1")

Viewer = Depends(require_role(Role.viewer))
Researcher = Depends(require_role(Role.researcher))
Admin = Depends(require_role(Role.admin))
Config = Depends(get_settings)

# Words a person types: letters, digits and ordinary punctuation, nothing that is markup.
Words = Annotated[str, Query(min_length=2, max_length=80, pattern=r"^[\w .,'&/()%+-]+$")]
Currency = Annotated[str, Query(pattern=r"^[A-Z]{3}$")]
_WORDS = r"^[\w .,'&/()%+-]+$"
_TITLE = r"^[^\x00-\x1f#<>\[\]{}|]+$"
OptionalWords = Annotated[str | None, Query(min_length=2, max_length=80, pattern=_WORDS)]
OptionalTitle = Annotated[str | None, Query(min_length=1, max_length=120, pattern=_TITLE)]


@router.get("/providers", response_model=list[service.ProviderOut])
def list_providers(actor: OrgActor = Viewer) -> list[service.ProviderOut]:
    return service.list_providers(actor)


class CredentialIn(BaseModel):
    values: dict[str, Annotated[str, Field(max_length=2000)]] = Field(max_length=8)


@router.put("/providers/{key}/credential", response_model=service.ProviderOut)
def set_credential(
    key: str, body: CredentialIn, actor: OrgActor = Admin, settings: Settings = Config
) -> service.ProviderOut:
    service.set_credential(actor, settings, key, body.values)
    actor.session.flush()
    return service.get_provider(actor, key)


@router.delete("/providers/{key}/credential", status_code=204)
def delete_credential(key: str, actor: OrgActor = Admin) -> Response:
    service.delete_credential(actor, key)
    return Response(status_code=204)


@router.post("/providers/{key}/test", response_model=service.CheckOut)
def test_provider(
    key: str, actor: OrgActor = Admin, settings: Settings = Config
) -> service.CheckOut:
    return service.check(actor, settings, key)


def _caveats(key: str, *more: str) -> list[str]:
    return [BY_KEY[key].note, *more]


class TariffOut(BaseModel):
    source: service.Source
    data_class: Literal["observed"]
    caveats: list[str]
    result: usitc.TariffResult


@router.get("/lookups/tariff", response_model=TariffOut)
def lookup_tariff(q: Words, actor: OrgActor = Researcher) -> TariffOut:
    """Tariff lines for a code or for product words, with the published general duty rate."""
    query = " ".join(q.split())
    result, source = service.lookup(
        actor,
        usitc.KEY,
        "search",
        (query.lower(),),
        timedelta(hours=24),
        usitc.TariffResult,
        lambda: usitc.search(query),
        usitc.PAGE + quote(query),
    )
    return TariffOut(
        source=source,
        data_class="observed",
        caveats=_caveats(
            usitc.KEY,
            "Choosing the tariff line for a product is a legal classification. "
            "Confirm it with a customs broker before you rely on the rate.",
        ),
        result=result,
    )


class RecallsOut(BaseModel):
    source: service.Source
    data_class: Literal["observed"]
    caveats: list[str]
    result: cpsc.RecallResult


@router.get("/lookups/recalls", response_model=RecallsOut)
def lookup_recalls(q: Words, actor: OrgActor = Researcher) -> RecallsOut:
    """Recalls whose product name contains the words given."""
    query = " ".join(q.split())
    result, source = service.lookup(
        actor,
        cpsc.KEY,
        "search",
        (query.lower(),),
        timedelta(hours=12),
        cpsc.RecallResult,
        lambda: cpsc.search(query),
        cpsc.PAGE,
    )
    return RecallsOut(
        source=source, data_class="observed", caveats=_caveats(cpsc.KEY), result=result
    )


class FxOut(BaseModel):
    source: service.Source
    data_class: Literal["observed"]
    caveats: list[str]
    result: frankfurter.Rate


@router.get("/lookups/fx", response_model=FxOut)
def lookup_fx(
    base: Currency,
    quote_currency: Annotated[str, Query(alias="quote", pattern=r"^[A-Z]{3}$")],
    actor: OrgActor = Researcher,
) -> FxOut:
    """The latest daily reference rate: units of `quote` for one unit of `base`."""
    if base == quote_currency:
        raise AppError(422, "invalid_request", "Choose two different currencies.")
    result, source = service.lookup(
        actor,
        frankfurter.KEY,
        "latest",
        (base, quote_currency),
        timedelta(hours=6),
        frankfurter.Rate,
        lambda: frankfurter.latest(base, quote_currency),
        frankfurter.PAGE,
    )
    return FxOut(
        source=source, data_class="observed", caveats=_caveats(frankfurter.KEY), result=result
    )


class InterestOut(BaseModel):
    source: service.Source
    # Monthly views are observed; the seasonal index is derived from them.
    data_class: Literal["observed"]
    seasonality_class: Literal["derived"]
    caveats: list[str]
    # Other articles that matched the words searched, for when the first is the wrong one.
    alternatives: list[str]
    result: wikimedia.Interest


@router.get("/lookups/interest", response_model=InterestOut)
def lookup_interest(
    q: OptionalWords = None,
    article: OptionalTitle = None,
    actor: OrgActor = Researcher,
    settings: Settings = Config,
) -> InterestOut:
    """Three years of monthly page views for an article named exactly, or found by words."""
    if (q is None) == (article is None):
        raise AppError(422, "invalid_request", "Give either words to search or an article title.")
    contact = settings.http_contact
    alternatives: list[str] = []
    if q is not None:
        words = " ".join(q.split())
        titles, _ = service.lookup(
            actor,
            wikimedia.KEY,
            "find",
            (words.lower(),),
            timedelta(days=7),
            wikimedia.Titles,
            lambda: wikimedia.find(words, contact),
            wikimedia.ARTICLE,
        )
        if not titles.titles:
            raise AppError(
                404,
                "not_found_at_source",
                "No English Wikipedia article matches those words. Try a more general name.",
            )
        article, alternatives = titles.titles[0], titles.titles[1:]
    title = " ".join((article or "").replace("_", " ").split())
    today = service.today()
    result, source = service.lookup(
        actor,
        wikimedia.KEY,
        "pageviews",
        (title, *wikimedia.window(today)),
        timedelta(days=3),
        wikimedia.Interest,
        lambda: wikimedia.pageviews(title, today, contact),
        wikimedia.page_url(title),
    )
    return InterestOut(
        source=source,
        data_class="observed",
        seasonality_class="derived",
        caveats=_caveats(
            wikimedia.KEY,
            "The seasonal index compares each calendar month with a typical month over the "
            "same three years. A news event can lift a single month.",
        ),
        alternatives=alternatives,
        result=result,
    )
