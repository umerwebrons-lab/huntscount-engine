"""The product catalog: file imports, the explorer, product pages and watchlists."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response

from huntscout.core.config import Settings, get_settings
from huntscout.modules.catalog import service
from huntscout.modules.identity.deps import OrgActor, require_role
from huntscout.modules.identity.policy import Role

router = APIRouter(prefix="/api/v1")

Viewer = Depends(require_role(Role.viewer))
Researcher = Depends(require_role(Role.researcher))
Config = Depends(get_settings)
AsinPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9]{10}$")]
# Words a person types: letters, digits and ordinary punctuation, nothing that is markup.
Words = Annotated[str, Query(min_length=2, max_length=80, pattern=r"^[\w .,'&/()%+-]+$")]


@router.post("/imports/preview", response_model=service.PreviewOut)
def preview_import(body: service.PreviewIn, _: OrgActor = Researcher) -> service.PreviewOut:
    """Reads the file's columns and suggests which field each one fills. Stores nothing."""
    return service.preview(body)


@router.post("/imports", response_model=service.ImportOut, status_code=201)
def run_import(body: service.ImportIn, actor: OrgActor = Researcher) -> service.ImportOut:
    return service.run_import(actor, body)


@router.get("/imports", response_model=list[service.ImportOut])
def list_imports(actor: OrgActor = Viewer) -> list[service.ImportOut]:
    return service.list_imports(actor)


@router.get("/products", response_model=service.Page)
def list_products(
    filters: Annotated[service.Filters, Query()], actor: OrgActor = Viewer
) -> service.Page:
    return service.list_products(actor, filters)


@router.post("/products", response_model=service.ProductDetail, status_code=201)
def create_product(body: service.ProductIn, actor: OrgActor = Researcher) -> service.ProductDetail:
    return service.create_product(actor, body)


@router.get("/products/{asin}", response_model=service.ProductDetail)
def get_product(asin: AsinPath, actor: OrgActor = Viewer) -> service.ProductDetail:
    return service.get_product(actor, asin)


@router.patch("/products/{asin}", response_model=service.ProductDetail)
def update_product(
    asin: AsinPath, body: service.ProductPatch, actor: OrgActor = Researcher
) -> service.ProductDetail:
    return service.update_product(actor, asin, body)


@router.delete("/products/{asin}", status_code=204)
def delete_product(asin: AsinPath, actor: OrgActor = Researcher) -> Response:
    service.delete_product(actor, asin)
    return Response(status_code=204)


@router.post("/products/{asin}/snapshots", response_model=service.ProductDetail, status_code=201)
def add_snapshot(
    asin: AsinPath, body: service.SnapshotIn, actor: OrgActor = Researcher
) -> service.ProductDetail:
    """Records figures for a date. The same date and label again replaces them."""
    return service.add_snapshot(actor, asin, body)


@router.post("/products/{asin}/refresh", response_model=service.RefreshOut)
def refresh_from_amazon(
    asin: AsinPath, actor: OrgActor = Researcher, settings: Settings = Config
) -> service.RefreshOut:
    """Reads the item through the workspace's own Amazon seller account and records it."""
    return service.refresh_from_amazon(actor, settings, asin)


@router.get("/amazon/search", response_model=service.AmazonSearchOut)
def amazon_search(
    q: Words, actor: OrgActor = Researcher, settings: Settings = Config
) -> service.AmazonSearchOut:
    """A keyword search of Amazon's catalog through the workspace's own seller account."""
    return service.amazon_search(actor, settings, " ".join(q.split()))


@router.get("/watchlists", response_model=list[service.WatchlistOut])
def list_watchlists(actor: OrgActor = Viewer) -> list[service.WatchlistOut]:
    return service.list_watchlists(actor)


@router.post("/watchlists", response_model=service.WatchlistOut, status_code=201)
def create_watchlist(
    body: service.WatchlistIn, actor: OrgActor = Researcher
) -> service.WatchlistOut:
    return service.create_watchlist(actor, body)


@router.patch("/watchlists/{watchlist_id}", response_model=service.WatchlistOut)
def rename_watchlist(
    watchlist_id: UUID, body: service.WatchlistIn, actor: OrgActor = Researcher
) -> service.WatchlistOut:
    return service.rename_watchlist(actor, watchlist_id, body)


@router.delete("/watchlists/{watchlist_id}", status_code=204)
def delete_watchlist(watchlist_id: UUID, actor: OrgActor = Researcher) -> Response:
    service.delete_watchlist(actor, watchlist_id)
    return Response(status_code=204)


@router.put("/watchlists/{watchlist_id}/items/{asin}", response_model=service.WatchlistOut)
def add_item(
    watchlist_id: UUID, asin: AsinPath, actor: OrgActor = Researcher
) -> service.WatchlistOut:
    return service.add_item(actor, watchlist_id, asin)


@router.delete("/watchlists/{watchlist_id}/items/{asin}", response_model=service.WatchlistOut)
def remove_item(
    watchlist_id: UUID, asin: AsinPath, actor: OrgActor = Researcher
) -> service.WatchlistOut:
    return service.remove_item(actor, watchlist_id, asin)
