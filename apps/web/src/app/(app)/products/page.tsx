"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState, type FormEvent } from "react";
import { AmazonSearchPanel } from "@/components/catalog/amazon-search";
import { useWorkspace } from "@/components/shell";
import { Empty, ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  COMPARE_LIMIT,
  NO_FILTERS,
  OLD_AFTER_DAYS,
  PRESETS,
  age,
  amazonConnected,
  day,
  filterProblems,
  firstDirection,
  isFiltered,
  money,
  productQuery,
  show,
  type FilterForm,
  type FilterProblems,
  type ProductDetail,
  type ProductPage,
  type SortKey,
  type Watchlist,
} from "@/lib/catalog";

const PAGE = 50;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function Field({
  label,
  name,
  form,
  issues,
  onChange,
  decimal = false,
}: {
  label: string;
  name: keyof FilterForm;
  form: FilterForm;
  issues: FilterProblems;
  onChange: (name: keyof FilterForm, value: string) => void;
  decimal?: boolean;
}) {
  const issue = issues[name];
  return (
    <div className="text-sm">
      <label className="block">
        {label}
        <input
          className="field mt-1"
          inputMode={decimal ? "decimal" : "numeric"}
          value={form[name]}
          aria-invalid={Boolean(issue)}
          aria-describedby={issue ? `issue-${name}` : undefined}
          onChange={(event) => onChange(name, event.target.value)}
        />
      </label>
      {issue && (
        <p id={`issue-${name}`} className="text-xs" style={{ color: "var(--critical)" }}>
          {issue}
        </p>
      )}
    </div>
  );
}

function SortHeader({
  label,
  column,
  sort,
  dir,
  onSort,
  left = false,
}: {
  label: string;
  column: SortKey;
  sort: SortKey;
  dir: "asc" | "desc";
  onSort: (column: SortKey) => void;
  left?: boolean;
}) {
  const active = sort === column;
  return (
    <th
      scope="col"
      aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : undefined}
      style={left ? undefined : { textAlign: "right" }}
      className="align-bottom"
    >
      <button type="button" className="cursor-pointer hover:underline" onClick={() => onSort(column)}>
        {label}
        {active && <span aria-hidden="true"> {dir === "asc" ? "↑" : "↓"}</span>}
      </button>
    </th>
  );
}

function Explorer() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canEdit = role !== "viewer";
  const router = useRouter();
  const linked = useSearchParams().get("watchlist") ?? "";

  const [form, setForm] = useState<FilterForm>(() => ({
    ...NO_FILTERS,
    watchlist: UUID.test(linked) ? linked : "",
  }));
  const [applied, setApplied] = useState(form);
  const [sort, setSort] = useState<SortKey>("updated");
  const [dir, setDir] = useState<"asc" | "desc">("desc");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ProductPage | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [amazon, setAmazon] = useState(false);

  const issues = filterProblems(form);
  const query = productQuery(applied, sort, dir, PAGE, offset);

  const load = useCallback(async () => {
    try {
      setPage(await api<ProductPage>(`products?${query}`, { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [orgId, query]);

  const loadWatchlists = useCallback(
    () => api<Watchlist[]>("watchlists", { orgId }).then(setWatchlists, () => setWatchlists([])),
    [orgId],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  useEffect(() => {
    void loadWatchlists();
    api<{ key: string; state: string }[]>("providers", { orgId }).then(
      (providers) => setAmazon(amazonConnected(providers)),
      () => setAmazon(false),
    );
  }, [loadWatchlists, orgId]);

  const change = (name: keyof FilterForm, value: string) => setForm((f) => ({ ...f, [name]: value }));

  function apply(next: FilterForm) {
    setForm(next);
    setApplied(next);
    setOffset(0);
    setPicked([]);
    setNotice("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (Object.keys(issues).length === 0) apply(form);
  }

  function sortBy(column: SortKey) {
    if (column === sort) setDir(dir === "asc" ? "desc" : "asc");
    else {
      setSort(column);
      setDir(firstDirection(column));
    }
    setOffset(0);
  }

  function toggle(asin: string) {
    setPicked((list) => (list.includes(asin) ? list.filter((a) => a !== asin) : [...list, asin]));
  }

  async function addToWatchlist() {
    const list = watchlists.find((w) => w.id === target);
    if (!list) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      for (const asin of picked) {
        await api(`watchlists/${list.id}/items/${asin}`, { method: "PUT", orgId });
      }
      setNotice(`Added ${picked.length} product${picked.length === 1 ? "" : "s"} to “${list.name}”.`);
      setPicked([]);
      await Promise.all([load(), loadWatchlists()]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Adding to the watchlist failed.");
    } finally {
      setBusy(false);
    }
  }

  async function addProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const asin = String(data.get("asin")).trim().toUpperCase();
    setError("");
    try {
      await api<ProductDetail>("products", {
        method: "POST",
        orgId,
        body: { asin, title: String(data.get("title")).trim() },
      });
      router.push(`/products/${asin}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Adding the product failed.");
    }
  }

  const filtered = isFiltered(applied);
  const empty = page !== null && page.total === 0;
  const canCompare = picked.length >= 2 && picked.length <= COMPARE_LIMIT;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl">
          <h1 className="text-2xl font-semibold">Product Explorer</h1>
          <p className="muted">
            The products this workspace is tracking. Figures come from files you import, numbers
            you record and, once it is connected, your own Amazon seller account. Sales and revenue
            are estimates made by whichever tool produced the file.
          </p>
        </div>
        {canEdit && (
          <Link href="/products/import" className="btn btn-primary">
            Import a file
          </Link>
        )}
      </div>

      {failure && <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />}
      {!page && !failure && <Loading label="Loading products" />}

      {empty && !filtered ? (
        <Empty title="No products yet">
          <p>
            Import a CSV that has an ASIN column, such as an export from a research tool, an Amazon
            report or your own spreadsheet. Each import is kept as a dated reading, so loading a
            newer file later builds a history for every product.
          </p>
          <p className="mt-2">
            Hunt Scout does not collect product data from Amazon&apos;s website. Nothing appears
            here until you load it.
          </p>
        </Empty>
      ) : (
        page && (
          <>
            <form onSubmit={submit} className="panel space-y-3" aria-label="Filters">
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
                <label className="col-span-2 block text-sm">
                  Title, brand or ASIN
                  <input
                    className="field mt-1"
                    maxLength={80}
                    value={form.q}
                    onChange={(event) => change("q", event.target.value)}
                  />
                </label>
                <label className="block text-sm">
                  Category
                  <select
                    className="field mt-1"
                    value={form.category}
                    onChange={(event) => change("category", event.target.value)}
                  >
                    <option value="">Any</option>
                    {page.categories.map((category) => (
                      <option key={category}>{category}</option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm">
                  Watchlist
                  <select
                    className="field mt-1"
                    value={form.watchlist}
                    onChange={(event) => change("watchlist", event.target.value)}
                  >
                    <option value="">Any</option>
                    {watchlists.map((list) => (
                      <option key={list.id} value={list.id}>
                        {list.name} ({list.count})
                      </option>
                    ))}
                  </select>
                </label>
                <Field label="Price from" name="minPrice" form={form} issues={issues} onChange={change} decimal />
                <Field label="Price to" name="maxPrice" form={form} issues={issues} onChange={change} decimal />
                <Field label="Reviews from" name="minReviews" form={form} issues={issues} onChange={change} />
                <Field label="Reviews to" name="maxReviews" form={form} issues={issues} onChange={change} />
                <Field label="Rating from" name="minRating" form={form} issues={issues} onChange={change} decimal />
                <Field label="Rating to" name="maxRating" form={form} issues={issues} onChange={change} decimal />
                <Field label="Rank up to" name="maxBsr" form={form} issues={issues} onChange={change} />
                <Field label="Units a month from" name="minSales" form={form} issues={issues} onChange={change} />
                <Field
                  label="Revenue a month from"
                  name="minRevenue"
                  form={form}
                  issues={issues}
                  onChange={change}
                  decimal
                />
                <Field label="Sellers up to" name="maxSellers" form={form} issues={issues} onChange={change} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button className="btn btn-primary" disabled={Object.keys(issues).length > 0}>
                  Apply filters
                </button>
                <button type="button" className="btn" disabled={!isFiltered(form)} onClick={() => apply(NO_FILTERS)}>
                  Clear filters
                </button>
              </div>
              <div>
                <p className="muted text-sm">
                  Starting points. Each one only sets the filters named under it; a product without
                  the figure a filter needs is left out.
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {PRESETS.map((preset) => (
                    <button
                      key={preset.name}
                      type="button"
                      className="btn btn-small text-left"
                      onClick={() => {
                        setSort(preset.sort);
                        setDir(firstDirection(preset.sort));
                        apply({ ...NO_FILTERS, ...preset.filters });
                      }}
                    >
                      {preset.name}
                      <span className="muted block text-xs font-normal">{preset.sets}</span>
                    </button>
                  ))}
                </div>
              </div>
            </form>

            {notice && <p role="status">{notice}</p>}
            {error && (
              <p role="alert" style={{ color: "var(--critical)" }}>
                {error}
              </p>
            )}

            {empty ? (
              <Empty title="No product matches these filters">
                Loosen a filter or clear them all. A filter on a figure leaves out every product
                that does not have that figure yet.
              </Empty>
            ) : (
              <section className="panel space-y-3" aria-label="Products">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p>
                    {page.total.toLocaleString("en-US")} product{page.total === 1 ? "" : "s"}
                    {filtered && (page.total === 1 ? " matches" : " match")}
                  </p>
                  {picked.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span>{picked.length} selected</span>
                      {canCompare ? (
                        <Link href={`/products/compare?asins=${picked.join(",")}`} className="btn btn-small">
                          Compare
                        </Link>
                      ) : (
                        <span className="muted">Select 2 to {COMPARE_LIMIT} to compare</span>
                      )}
                      {canEdit && watchlists.length > 0 && (
                        <>
                          <label>
                            <span className="sr-only">Watchlist to add to</span>
                            <select
                              className="field"
                              style={{ width: "auto", padding: "0.25rem 0.5rem" }}
                              value={target}
                              onChange={(event) => setTarget(event.target.value)}
                            >
                              <option value="">Add to watchlist…</option>
                              {watchlists.map((list) => (
                                <option key={list.id} value={list.id}>
                                  {list.name}
                                </option>
                              ))}
                            </select>
                          </label>
                          <button
                            type="button"
                            className="btn btn-small"
                            disabled={!target || busy}
                            onClick={() => void addToWatchlist()}
                          >
                            Add
                          </button>
                        </>
                      )}
                      <button type="button" className="btn btn-small" onClick={() => setPicked([])}>
                        Clear selection
                      </button>
                    </div>
                  )}
                </div>
                <div className="relative overflow-x-auto">
                  <table className="numbers w-full text-sm">
                    <caption className="sr-only">Products in this workspace</caption>
                    <thead>
                      <tr>
                        <th scope="col">
                          <span className="sr-only">Select</span>
                        </th>
                        <SortHeader label="Product" column="title" sort={sort} dir={dir} onSort={sortBy} left />
                        <SortHeader label="Price" column="price" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Reviews" column="reviews" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Rating" column="rating" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Rank" column="bsr" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Units a month" column="sales" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Revenue a month" column="revenue" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader
                          label="Revenue per review"
                          column="revenue_per_review"
                          sort={sort}
                          dir={dir}
                          onSort={sortBy}
                        />
                        <SortHeader label="Sellers" column="sellers" sort={sort} dir={dir} onSort={sortBy} />
                        <SortHeader label="Figures from" column="updated" sort={sort} dir={dir} onSort={sortBy} />
                      </tr>
                    </thead>
                    <tbody>
                      {page.items.map((product) => {
                        const name = product.title || "Untitled product";
                        const days = product.observed_on ? age(product.observed_on) : 0;
                        return (
                          <tr key={product.asin} className="border-t" style={{ borderColor: "var(--border)" }}>
                            <td style={{ textAlign: "left" }}>
                              <input
                                type="checkbox"
                                checked={picked.includes(product.asin)}
                                aria-label={`Select ${name} ${product.asin}`}
                                onChange={() => toggle(product.asin)}
                              />
                            </td>
                            <th scope="row" className="max-w-xs min-w-48">
                              <Link href={`/products/${product.asin}`} className="font-medium break-words underline">
                                {name}
                              </Link>
                              <span className="muted block text-xs">
                                {product.asin}
                                {product.brand && ` · ${product.brand}`}
                              </span>
                            </th>
                            <td>{show("price", product.price)}</td>
                            <td>{show("review_count", product.review_count)}</td>
                            <td>{show("rating", product.rating)}</td>
                            <td>{show("bsr", product.bsr)}</td>
                            <td>{show("monthly_sales", product.monthly_sales)}</td>
                            <td>{show("monthly_revenue", product.monthly_revenue)}</td>
                            <td>{money(product.revenue_per_review)}</td>
                            <td>{show("seller_count", product.seller_count)}</td>
                            <td className="whitespace-nowrap">
                              {product.observed_on ? day(product.observed_on) : "No figures yet"}
                              {days > OLD_AFTER_DAYS && (
                                <span className="block text-xs">
                                  <span aria-hidden="true" style={{ color: "var(--warning)" }}>
                                    ▲{" "}
                                  </span>
                                  {days} days old
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <p className="muted text-sm">
                  Units and revenue a month are estimates. Revenue per review divides the revenue
                  estimate by the number of reviews: a rough sign of how much a listing earns for
                  the review count a newcomer has to catch up with.
                </p>
                {page.total > PAGE && (
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <button
                      type="button"
                      className="btn btn-small"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - PAGE))}
                    >
                      Previous
                    </button>
                    <span>
                      {offset + 1} to {offset + page.items.length} of {page.total.toLocaleString("en-US")}
                    </span>
                    <button
                      type="button"
                      className="btn btn-small"
                      disabled={offset + PAGE >= page.total}
                      onClick={() => setOffset(offset + PAGE)}
                    >
                      Next
                    </button>
                  </div>
                )}
              </section>
            )}
          </>
        )
      )}

      {canEdit && page && (
        <details className="panel">
          <summary className="cursor-pointer font-medium">Find products in Amazon&apos;s catalog</summary>
          <div className="mt-3">
            {amazon ? (
              <AmazonSearchPanel orgId={orgId} onAdded={() => void load()} />
            ) : (
              <p className="muted text-sm">
                This reads Amazon through your own seller account, which is not connected yet. A
                workspace admin can connect it under{" "}
                <Link href="/data-sources" className="underline">
                  Data sources
                </Link>
                . It is free for a private app on a Professional seller account.
              </p>
            )}
          </div>
        </details>
      )}

      {canEdit && page && (
        <details className="panel">
          <summary className="cursor-pointer font-medium">Add one product by its ASIN</summary>
          <form onSubmit={addProduct} className="mt-3 flex flex-wrap items-end gap-2">
            <label className="text-sm">
              ASIN
              <input
                name="asin"
                className="field mt-1"
                required
                pattern="[A-Za-z0-9]{10}"
                title="The 10 letters and digits Amazon gives a listing"
                maxLength={10}
              />
            </label>
            <label className="min-w-48 flex-1 text-sm">
              Title (optional)
              <input name="title" className="field mt-1" maxLength={500} />
            </label>
            <button className="btn">Add product</button>
          </form>
          <p className="muted mt-2 text-sm">
            The product starts with no figures. Record what you read on its listing on the next screen.
          </p>
        </details>
      )}
    </div>
  );
}

export default function ProductExplorer() {
  return (
    <Suspense fallback={<Loading label="Loading products" />}>
      <Explorer />
    </Suspense>
  );
}
