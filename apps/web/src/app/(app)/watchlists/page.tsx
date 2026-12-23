"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import type { Watchlist } from "@/lib/catalog";

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export default function Watchlists() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canEdit = role !== "viewer";

  const [lists, setLists] = useState<Watchlist[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setLists(await api<Watchlist[]>("watchlists", { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setError("");
    try {
      await api("watchlists", {
        method: "POST",
        orgId,
        body: { name: String(new FormData(form).get("name")).trim() },
      });
      form.reset();
      await load();
    } catch (e) {
      setError(message(e, "Creating the watchlist failed."));
    }
  }

  async function rename(event: FormEvent<HTMLFormElement>, list: Watchlist) {
    event.preventDefault();
    setError("");
    try {
      await api(`watchlists/${list.id}`, {
        method: "PATCH",
        orgId,
        body: { name: String(new FormData(event.currentTarget).get("name")).trim() },
      });
      setRenaming(null);
      await load();
    } catch (e) {
      setError(message(e, "Renaming the watchlist failed."));
    }
  }

  async function remove(list: Watchlist) {
    if (!confirm(`Delete the watchlist “${list.name}”? Its products stay in the catalog.`)) return;
    setError("");
    try {
      await api(`watchlists/${list.id}`, { method: "DELETE", orgId });
      await load();
    } catch (e) {
      setError(message(e, "Deleting the watchlist failed."));
    }
  }

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Watchlists</h1>
        <p className="muted">
          Named groups of products, such as a shortlist for one idea. A product can be on several.
          Add products from the Product Explorer or from a product&apos;s own page.
        </p>
      </div>

      {canEdit && (
        <form onSubmit={create} className="panel flex flex-wrap items-end gap-2">
          <label className="min-w-48 flex-1">
            New watchlist name
            <input name="name" className="field mt-1" required maxLength={80} />
          </label>
          <button className="btn btn-primary">Create watchlist</button>
        </form>
      )}
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}

      {failure && <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />}
      {!lists && !failure && <Loading label="Loading watchlists" />}
      {lists && lists.length === 0 && (
        <p className="panel muted">No watchlists in this workspace yet.</p>
      )}
      {lists && lists.length > 0 && (
        <ul className="space-y-3">
          {lists.map((list) => (
            <li key={list.id} className="panel flex flex-wrap items-center justify-between gap-3">
              {renaming === list.id ? (
                <form onSubmit={(event) => void rename(event, list)} className="flex flex-1 flex-wrap items-end gap-2">
                  <label className="min-w-40 flex-1 text-sm">
                    New name for {list.name}
                    <input name="name" className="field mt-1" required maxLength={80} defaultValue={list.name} />
                  </label>
                  <button className="btn btn-small btn-primary">Save name</button>
                  <button type="button" className="btn btn-small" onClick={() => setRenaming(null)}>
                    Cancel
                  </button>
                </form>
              ) : (
                <>
                  <div className="min-w-0">
                    <h2 className="font-semibold break-words">{list.name}</h2>
                    <p className="muted text-sm">
                      {list.count} product{list.count === 1 ? "" : "s"}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link href={`/products?watchlist=${list.id}`} className="btn btn-small">
                      View products<span className="sr-only"> in {list.name}</span>
                    </Link>
                    {canEdit && (
                      <>
                        <button type="button" className="btn btn-small" onClick={() => setRenaming(list.id)}>
                          Rename<span className="sr-only"> {list.name}</span>
                        </button>
                        <button type="button" className="btn btn-small" onClick={() => void remove(list)}>
                          Delete<span className="sr-only"> {list.name}</span>
                        </button>
                      </>
                    )}
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
