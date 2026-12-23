"""Connections, live checks, the call log and cached lookups."""

import hashlib
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from urllib.parse import quote_plus
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import Integer, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from huntscout.core.config import Settings
from huntscout.core.db import get_engine, set_org_context
from huntscout.core.errors import AppError, not_found
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.providers import crypto, http
from huntscout.modules.providers.connectors import cpsc, frankfurter, spapi, usitc, wikimedia
from huntscout.modules.providers.models import ProviderCache, ProviderCall, ProviderConnection
from huntscout.modules.providers.registry import BY_KEY, PROVIDERS, Provider

State = Literal[
    "verified_live",
    "unverified",
    "failing",
    "awaiting_credentials",
    "manual_import",
    "planned",
    "disabled",
]

# A workspace may make this many real calls to one source in a minute. The sources are free
# and shared; this keeps a runaway client from leaning on them.
CALLS_PER_MINUTE = 30


def today() -> date:
    return datetime.now(UTC).date()


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(moment: datetime | None) -> datetime | None:
    """The database answers in its own time zone; the API always answers in UTC."""
    return moment.astimezone(UTC) if moment else None


def provider(key: str) -> Provider:
    found = BY_KEY.get(key)
    if found is None:
        raise not_found()
    return found


def _connection(session: Session, org_id: UUID, key: str) -> ProviderConnection | None:
    return session.scalar(
        select(ProviderConnection).where(
            ProviderConnection.org_id == org_id, ProviderConnection.provider_key == key
        )
    )


def _ensure_connection(session: Session, org_id: UUID, key: str) -> ProviderConnection:
    session.execute(
        insert(ProviderConnection)
        .values(org_id=org_id, provider_key=key)
        .on_conflict_do_nothing(index_elements=["org_id", "provider_key"])
    )
    return session.scalars(
        select(ProviderConnection).where(
            ProviderConnection.org_id == org_id, ProviderConnection.provider_key == key
        )
    ).one()


def state(definition: Provider, connection: ProviderConnection | None) -> State:
    """A source is live only after a real call succeeded; nothing else earns that word."""
    if definition.kind == "disabled":
        return "disabled"
    if definition.kind == "manual":
        return "manual_import"
    if definition.kind == "planned":
        return "planned"
    if definition.kind == "credentials" and (connection is None or connection.credential is None):
        return "awaiting_credentials"
    if connection is None or connection.last_check_ok is None:
        return "unverified"
    return "verified_live" if connection.last_check_ok else "failing"


class FieldOut(BaseModel):
    name: str
    label: str
    secret: bool


class ProviderOut(BaseModel):
    key: str
    name: str
    gives: str
    kind: str
    state: State
    cost: str
    terms: str
    docs_url: str
    note: str
    fields: list[FieldOut]
    has_credential: bool
    credential_set_at: datetime | None
    last_check_at: datetime | None
    last_check_detail: str | None
    # Real network calls in the last 30 days. Answers served from the cache are not calls.
    calls_30d: int
    failed_30d: int


def _usage(actor: OrgActor) -> dict[str, tuple[int, int]]:
    failed = func.sum(cast(~ProviderCall.ok, Integer))
    rows = actor.session.execute(
        select(ProviderCall.provider_key, func.count(), failed)
        .where(
            ProviderCall.org_id == actor.org_id,
            ProviderCall.created_at > _now() - timedelta(days=30),
        )
        .group_by(ProviderCall.provider_key)
    )
    return {key: (int(total), int(bad or 0)) for key, total, bad in rows}


def _out(
    definition: Provider, connection: ProviderConnection | None, usage: tuple[int, int]
) -> ProviderOut:
    return ProviderOut(
        key=definition.key,
        name=definition.name,
        gives=definition.gives,
        kind=definition.kind,
        state=state(definition, connection),
        cost=definition.cost,
        terms=definition.terms,
        docs_url=definition.docs_url,
        note=definition.note,
        fields=[FieldOut(name=f.name, label=f.label, secret=f.secret) for f in definition.fields],
        has_credential=connection is not None and connection.credential is not None,
        credential_set_at=_utc(connection.credential_set_at) if connection else None,
        last_check_at=_utc(connection.last_check_at) if connection else None,
        last_check_detail=connection.last_check_detail if connection else None,
        calls_30d=usage[0],
        failed_30d=usage[1],
    )


def list_providers(actor: OrgActor) -> list[ProviderOut]:
    rows = actor.session.scalars(
        select(ProviderConnection).where(ProviderConnection.org_id == actor.org_id)
    )
    connections = {row.provider_key: row for row in rows}
    usage = _usage(actor)
    return [
        _out(definition, connections.get(definition.key), usage.get(definition.key, (0, 0)))
        for definition in PROVIDERS
    ]


def get_provider(actor: OrgActor, key: str) -> ProviderOut:
    definition = provider(key)
    connection = _connection(actor.session, actor.org_id, key)
    return _out(definition, connection, _usage(actor).get(key, (0, 0)))


def set_credential(actor: OrgActor, settings: Settings, key: str, values: dict[str, str]) -> None:
    definition = provider(key)
    if definition.kind != "credentials":
        raise AppError(409, "no_credential_needed", "This source does not take a credential.")
    wanted = {field.name for field in definition.fields}
    if set(values) != wanted or any(not value.strip() for value in values.values()):
        names = ", ".join(field.label for field in definition.fields)
        raise AppError(422, "invalid_credential", f"Give every field: {names}.")
    connection = _ensure_connection(actor.session, actor.org_id, key)
    connection.credential = crypto.seal(settings, {k: v.strip() for k, v in values.items()})
    connection.credential_set_by = actor.user.id
    connection.credential_set_at = _now()
    # A new credential has not been checked yet.
    connection.last_check_at = None
    connection.last_check_ok = None
    connection.last_check_detail = None
    identity.audit(actor.session, actor.org_id, actor.user.id, "provider.credential_set", key)


def delete_credential(actor: OrgActor, key: str) -> None:
    provider(key)
    connection = _connection(actor.session, actor.org_id, key)
    if connection is None or connection.credential is None:
        return
    connection.credential = None
    connection.credential_set_by = None
    connection.credential_set_at = None
    connection.last_check_at = None
    connection.last_check_ok = None
    connection.last_check_detail = None
    identity.audit(actor.session, actor.org_id, actor.user.id, "provider.credential_deleted", key)


def _bookkeep(
    org_id: UUID, key: str, operation: str, calls: list[http.Call], ok: bool, detail: str
) -> None:
    """Records the calls that really went out, and what they showed, in its own transaction.

    A failed lookup rolls the request back; the record of the failure must survive that.
    Nothing is written when no call was made: an open breaker tells us nothing new.
    """
    if not calls:
        return
    with Session(get_engine()) as session, session.begin():
        set_org_context(session, org_id)
        for call in calls:
            session.add(
                ProviderCall(
                    org_id=org_id,
                    provider_key=key,
                    operation=operation,
                    ok=call.ok,
                    status_code=call.status,
                    duration_ms=call.duration_ms,
                )
            )
        connection = _ensure_connection(session, org_id, key)
        connection.last_check_at = _now()
        connection.last_check_ok = ok
        connection.last_check_detail = detail[:300]


def counting() -> AbstractContextManager[list[http.Call]]:
    """Counts the real calls made inside the block, whichever source they went to."""
    return http.recording()


def failure_kind(exc: AppError) -> Literal["busy", "refused", "unavailable", "other"]:
    """Why a lookup failed, for code that must decide whether trying again can help.

    busy: asked to slow down. refused: our credentials or permissions were turned down, so
    a retry cannot pass. unavailable: the source failed and may recover. other: not a
    failure of the source at all (nothing by that name, not connected).
    """
    cause = exc.__cause__
    upstream = cause.status if isinstance(cause, http.ProviderError) else None
    if exc.status == 429 or upstream == 429:
        return "busy"
    if exc.status != 502:
        return "other"
    return "refused" if upstream in (400, 401, 403) else "unavailable"


def _limit(actor: OrgActor, key: str) -> None:
    recent = actor.session.scalar(
        select(func.count()).where(
            ProviderCall.org_id == actor.org_id,
            ProviderCall.provider_key == key,
            ProviderCall.created_at > _now() - timedelta(minutes=1),
        )
    )
    if (recent or 0) >= CALLS_PER_MINUTE:
        raise AppError(
            429, "too_many_lookups", "Too many requests to this source. Wait a minute, then retry."
        )


def _run[T](
    actor: OrgActor, key: str, operation: str, fetch: Callable[[], T], describe: Callable[[T], str]
) -> T:
    """One operation against a source, with every real call logged whatever the outcome."""
    _limit(actor, key)
    with http.recording() as calls:
        try:
            result = fetch()
        except http.ProviderError as exc:
            # "Nothing by that name" is an answer from a source that works.
            _bookkeep(actor.org_id, key, operation, calls, exc.status == 404, exc.detail)
            raise
    _bookkeep(actor.org_id, key, operation, calls, True, describe(result))
    return result


class CheckOut(BaseModel):
    ok: bool
    detail: str
    provider: ProviderOut


_CHECKS: dict[str, Callable[[Settings], str]] = {
    usitc.KEY: lambda _: usitc.check(),
    cpsc.KEY: lambda _: cpsc.check(),
    frankfurter.KEY: lambda _: frankfurter.check(),
    wikimedia.KEY: lambda settings: wikimedia.check(today(), settings.http_contact),
}


def _amazon(actor: OrgActor, settings: Settings) -> spapi.Credentials:
    """The workspace's own Amazon credentials, decrypted for this request only."""
    definition = provider(spapi.KEY)
    connection = _connection(actor.session, actor.org_id, spapi.KEY)
    if connection is None or connection.credential is None:
        raise AppError(
            409,
            "awaiting_credentials",
            f"{definition.name} is not connected. A workspace admin can connect it under "
            "Data sources.",
        )
    try:
        return spapi.Credentials.from_values(crypto.unseal(settings, connection.credential))
    except KeyError as exc:
        raise AppError(
            409, "credential_unreadable", "The stored credential is incomplete. Enter it again."
        ) from exc


def check(actor: OrgActor, settings: Settings, key: str) -> CheckOut:
    """Makes a real call to the source and records the outcome."""
    provider(key)
    run = _CHECKS.get(key)
    if key == spapi.KEY:
        credentials = _amazon(actor, settings)

        def run(_: Settings) -> str:
            return spapi.check(credentials)

    if run is None:
        raise AppError(409, "no_live_check", "This source has no connection check.")
    try:
        detail, ok = _run(actor, key, "check", lambda: run(settings), lambda text: text), True
    except http.ProviderError as exc:
        detail, ok = exc.detail, False
    identity.audit(actor.session, actor.org_id, actor.user.id, "provider.checked", key, {"ok": ok})
    actor.session.expire_all()
    return CheckOut(ok=ok, detail=detail, provider=get_provider(actor, key))


class Source(BaseModel):
    provider: str
    name: str
    # A page where a person can see the same data at the source.
    url: str
    retrieved_at: datetime
    # True when this answer came from the workspace's cache, not from a call made just now.
    cached: bool


def lookup[T: BaseModel](
    actor: OrgActor,
    key: str,
    operation: str,
    arguments: tuple[str, ...],
    ttl: timedelta,
    model: type[T],
    fetch: Callable[[], T],
    page_url: str,
) -> tuple[T, Source]:
    """A cached answer while it is fresh; otherwise one real lookup, logged either way."""
    definition = provider(key)
    digest = hashlib.sha256("\x1f".join((operation, *arguments)).encode()).hexdigest()
    row = actor.session.get(ProviderCache, (actor.org_id, key, digest))
    if row is not None and row.expires_at > _now():
        try:
            cached = model.model_validate(row.payload)
        except ValidationError:
            cached = None  # written by an older version of the code: fetch again
        if cached is not None:
            source = Source(
                provider=key,
                name=definition.name,
                url=page_url,
                retrieved_at=row.fetched_at.astimezone(UTC),
                cached=True,
            )
            return cached, source
    try:
        result = _run(actor, key, operation, fetch, lambda _: "The last lookup succeeded.")
    except http.ProviderError as exc:
        status = 404 if exc.status == 404 else 502
        code = "not_found_at_source" if status == 404 else "source_unavailable"
        raise AppError(status, code, f"{definition.name}: {exc.detail}") from exc
    fetched = _now()
    payload: dict[str, Any] = result.model_dump(mode="json")
    actor.session.execute(
        delete(ProviderCache).where(
            ProviderCache.org_id == actor.org_id, ProviderCache.expires_at < fetched
        )
    )
    actor.session.execute(
        insert(ProviderCache)
        .values(
            org_id=actor.org_id,
            provider_key=key,
            cache_key=digest,
            payload=payload,
            fetched_at=fetched,
            expires_at=fetched + ttl,
        )
        .on_conflict_do_update(
            index_elements=["org_id", "provider_key", "cache_key"],
            set_={"payload": payload, "fetched_at": fetched, "expires_at": fetched + ttl},
        )
    )
    source = Source(
        provider=key, name=definition.name, url=page_url, retrieved_at=fetched, cached=False
    )
    return result, source


# --- recalls ------------------------------------------------------------------------------

RECALLS = cpsc.KEY
# How long one answer about recalls is reused. Recalls are published a few times a week.
RECALLS_FRESH = timedelta(hours=12)


def recall_search(actor: OrgActor, words: str) -> tuple[cpsc.RecallResult, Source]:
    """Recalls whose product name contains the words. One cache for every caller."""
    query = " ".join(words.split())
    return lookup(
        actor,
        cpsc.KEY,
        "search",
        (query.lower(),),
        RECALLS_FRESH,
        cpsc.RecallResult,
        lambda: cpsc.search(query),
        cpsc.PAGE,
    )


# --- public interest ----------------------------------------------------------------------

INTEREST = wikimedia.KEY
# How long three years of monthly page views are reused: a new month arrives once a month.
INTEREST_FRESH = timedelta(days=3)


def interest_titles(
    actor: OrgActor, settings: Settings, words: str
) -> tuple[wikimedia.Titles, Source]:
    """English Wikipedia article titles that match the words, best first."""
    query = " ".join(words.split())
    contact = settings.http_contact
    return lookup(
        actor,
        wikimedia.KEY,
        "find",
        (query.lower(),),
        timedelta(days=7),
        wikimedia.Titles,
        lambda: wikimedia.find(query, contact),
        wikimedia.ARTICLE,
    )


def interest_views(
    actor: OrgActor, settings: Settings, article: str
) -> tuple[wikimedia.Interest, Source]:
    """Three years of monthly page views of the article with exactly this title."""
    title = " ".join(article.replace("_", " ").split())
    day = today()
    contact = settings.http_contact
    return lookup(
        actor,
        wikimedia.KEY,
        "pageviews",
        (title, *wikimedia.window(day)),
        INTEREST_FRESH,
        wikimedia.Interest,
        lambda: wikimedia.pageviews(title, day, contact),
        wikimedia.page_url(title),
    )


# --- Amazon, with the workspace's own account ----------------------------------------------

_OK = "The last call succeeded."


def _unavailable(key: str, exc: http.ProviderError) -> AppError:
    status = 404 if exc.status == 404 else 502
    code = "not_found_at_source" if status == 404 else "source_unavailable"
    return AppError(status, code, f"{provider(key).name}: {exc.detail}")


class AmazonReading(BaseModel):
    item: spapi.CatalogItem
    # None when the offers could not be read; `notes` says why.
    offers: spapi.Offers | None
    notes: list[str]


def amazon_reading(actor: OrgActor, settings: Settings, asin: str) -> AmazonReading:
    """What Amazon says about one item now: the catalog entry, then its offers.

    The catalog entry is required. The offers need a second role on the app, so a refusal
    there is reported in the notes and the rest is still returned.
    """
    credentials = _amazon(actor, settings)
    try:
        found = _run(
            actor, spapi.KEY, "catalog_item", lambda: spapi.item(credentials, asin), lambda _: _OK
        )
    except http.ProviderError as exc:
        raise _unavailable(spapi.KEY, exc) from exc
    notes: list[str] = []
    offers: spapi.Offers | None = None
    try:
        offers = _run(
            actor, spapi.KEY, "item_offers", lambda: spapi.offers(credentials, asin), lambda _: _OK
        )
    except http.ProviderError as exc:
        notes.append(f"Price and number of offers were not read. {exc.detail}")
    return AmazonReading(item=found, offers=offers, notes=notes)


def amazon_search(
    actor: OrgActor, settings: Settings, words: str
) -> tuple[spapi.SearchResult, Source]:
    """A keyword search of Amazon's catalog, kept for an hour so a repeat costs no call."""
    credentials = _amazon(actor, settings)
    return lookup(
        actor,
        spapi.KEY,
        "search",
        (words.lower(),),
        timedelta(hours=1),
        spapi.SearchResult,
        lambda: spapi.search(credentials, words),
        "https://www.amazon.com/s?k=" + quote_plus(words),
    )
