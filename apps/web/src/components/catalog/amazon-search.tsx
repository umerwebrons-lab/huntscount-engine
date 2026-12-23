"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { SourceLine } from "@/components/sources/source-line";
import { ApiError, api } from "@/lib/client";
import { show, type AmazonItem, type AmazonSearch } from "@/lib/catalog";

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

/**
 * A keyword search of Amazon's catalog through the workspace's own seller account.
 * Adding an item puts it in the catalog and reads its price, rank and offers once.
 */
export function AmazonSearchPanel({ orgId, onAdded }: { orgId: string; onAdded: () => void }) {
  const [words, setWords] = useState("");
  const [found, setFound] = useState<AmazonSearch | null>(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState("");
  const [added, setAdded] = useState<Record<string, string>>({});

  async function search(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const query = encodeURIComponent(words.trim().replace(/\s+/g, " "));
      setFound(await api<AmazonSearch>(`amazon/search?q=${query}`, { orgId }));
      setAdded({});
    } catch (e) {
      setFound(null);
      setError(message(e, "The search failed."));
    } finally {
      setBusy(false);
    }
  }

  async function add(item: AmazonItem) {
    setAdding(item.asin);
    setError("");
    try {
      await api("products", {
        method: "POST",
        orgId,
        body: { asin: item.asin, title: item.title, brand: item.brand, category: item.category },
      });
      let note = "Added, with today's figures from Amazon.";
      try {
        await api(`products/${item.asin}/refresh`, { method: "POST", orgId });
      } catch (e) {
        // The product is in the catalog either way; say plainly that the figures were not read.
        note = `Added, but its figures were not read: ${message(e, "the call failed.")}`;
      }
      setAdded((current) => ({ ...current, [item.asin]: note }));
      onAdded();
    } catch (e) {
      setError(message(e, "Adding the product failed."));
    } finally {
      setAdding("");
    }
  }

  return (
    <div className="space-y-3">
      <form onSubmit={search} className="flex flex-wrap items-end gap-2">
        <label className="min-w-48 flex-1 text-sm">
          Words to search Amazon&apos;s catalog for
          <input
            className="field mt-1"
            required
            minLength={2}
            maxLength={80}
            pattern="[\p{L}\p{N}_ .,'&\/\(\)%+\-]+"
            title="Letters, digits, spaces and ordinary punctuation"
            value={words}
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <button className="btn" disabled={busy}>
          {busy ? "Searching…" : "Search Amazon"}
        </button>
      </form>
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {found && (
        <>
          <p>
            {found.items.length === 0
              ? `Amazon returned nothing for “${found.query}”.`
              : `Amazon says ${found.total.toLocaleString("en-US")} items match “${found.query}”. The first ${found.items.length} are shown.`}
          </p>
          {found.items.length > 0 && (
            <div className="relative overflow-x-auto">
              <table className="numbers w-full text-sm">
                <caption className="sr-only">Items found in Amazon&apos;s catalog</caption>
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col">Category</th>
                    <th scope="col" style={{ textAlign: "right" }}>
                      Rank
                    </th>
                    <th scope="col">
                      <span className="sr-only">Add</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {found.items.map((item) => {
                    const name = item.title || "Untitled item";
                    const tracked = item.in_catalog || added[item.asin] !== undefined;
                    return (
                      <tr key={item.asin} className="border-t" style={{ borderColor: "var(--border)" }}>
                        <th scope="row" className="max-w-md min-w-48">
                          <span className="break-words">{name}</span>
                          <span className="muted block text-xs">
                            {item.asin}
                            {item.brand && ` · ${item.brand}`}
                          </span>
                        </th>
                        <td style={{ textAlign: "left" }} className="break-words">
                          {item.category || "—"}
                        </td>
                        <td className="whitespace-nowrap">{show("bsr", item.rank)}</td>
                        <td style={{ textAlign: "left" }}>
                          {tracked ? (
                            <>
                              <Link href={`/products/${item.asin}`} className="underline">
                                In your catalog<span className="sr-only"> ({name})</span>
                              </Link>
                              {added[item.asin] && <span className="muted block text-xs">{added[item.asin]}</span>}
                            </>
                          ) : (
                            <button
                              type="button"
                              className="btn btn-small"
                              disabled={adding !== ""}
                              onClick={() => void add(item)}
                            >
                              {adding === item.asin ? "Adding…" : "Add"}
                              <span className="sr-only"> {name}</span>
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <SourceLine source={found.source} caveats={found.caveats} />
        </>
      )}
    </div>
  );
}
