"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useWorkspace } from "@/components/shell";
import { Empty, ErrorState, Loading } from "@/components/states";
import { api } from "@/lib/client";
import {
  COMPARE_LIMIT,
  FIGURES,
  day,
  money,
  parseAsins,
  show,
  type Product,
  type ProductDetail,
} from "@/lib/catalog";

type Loaded = { products: Product[]; missing: string[] };

function Compare() {
  const { org } = useWorkspace();
  const orgId = org.id;
  const asked = useSearchParams().get("asins") ?? "";
  const asins = parseAsins(asked);
  const key = asins.join(",");

  const [loaded, setLoaded] = useState<(Loaded & { key: string }) | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    const list = key ? key.split(",") : [];
    const results = await Promise.allSettled(
      list.map((asin) => api<ProductDetail>(`products/${asin}`, { orgId })),
    );
    const products: Product[] = [];
    const missing: string[] = [];
    results.forEach((result, index) => {
      if (result.status === "fulfilled") products.push(result.value.product);
      else if (result.reason?.status === 404) missing.push(list[index]);
    });
    if (products.length + missing.length < list.length) setFailed(true);
    else setLoaded({ products, missing, key });
  }, [key, orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  const intro = (
    <div>
      <p className="text-sm">
        <Link href="/products" className="underline">
          Product Explorer
        </Link>
      </p>
      <h1 className="text-2xl font-semibold">Compare products</h1>
    </div>
  );

  if (asins.length < 2) {
    return (
      <div className="max-w-3xl space-y-4">
        {intro}
        <Empty title="Pick the products first">
          Select 2 to {COMPARE_LIMIT} products in the Product Explorer, then choose Compare.
        </Empty>
      </div>
    );
  }
  if (failed) {
    return (
      <div className="max-w-3xl space-y-4">
        {intro}
        <ErrorState message="The products could not be loaded." onRetry={load} />
      </div>
    );
  }
  if (!loaded || loaded.key !== key) return <Loading label="Loading the products" />;

  const { products, missing } = loaded;
  const without = (asin: string) =>
    `/products/compare?asins=${products
      .map((p) => p.asin)
      .filter((a) => a !== asin)
      .join(",")}`;
  const size = (p: Product) =>
    p.length_in && p.width_in && p.height_in ? `${p.length_in} × ${p.width_in} × ${p.height_in} in` : "—";

  const rows: { label: string; cell: (p: Product) => string }[] = [
    ...FIGURES.map(({ key: figure, label }) => ({
      label,
      cell: (p: Product) => show(figure, p[figure]),
    })),
    { label: "Revenue a month per review", cell: (p) => money(p.revenue_per_review) },
    { label: "Brand", cell: (p) => p.brand || "—" },
    { label: "Category", cell: (p) => p.category || "—" },
    { label: "Weight", cell: (p) => (p.weight_lb ? `${p.weight_lb} lb` : "—") },
    { label: "Size", cell: size },
    { label: "Figures from", cell: (p) => (p.observed_on ? day(p.observed_on) : "No figures yet") },
  ];

  return (
    <div className="space-y-4">
      {intro}
      {missing.length > 0 && (
        <p role="status" className="panel" style={{ padding: "0.75rem 1rem" }}>
          Not in this workspace&apos;s catalog and left out: {missing.join(", ")}.
        </p>
      )}
      {products.length === 0 ? (
        <Empty title="Nothing to compare">None of the chosen products is in this workspace.</Empty>
      ) : (
        <section className="panel space-y-3">
          <div className="relative overflow-x-auto">
            <table className="numbers w-full text-sm">
              <caption className="sr-only">The chosen products side by side</caption>
              <thead>
                <tr>
                  <th scope="col">
                    <span className="sr-only">Figure</span>
                  </th>
                  {products.map((product) => (
                    <th key={product.asin} scope="col" className="max-w-56 min-w-40 align-top" style={{ textAlign: "right" }}>
                      <Link
                        href={`/products/${product.asin}`}
                        className="font-medium break-words underline"
                        style={{ color: "var(--text)" }}
                      >
                        {product.title || "Untitled product"}
                      </Link>
                      <span className="block text-xs">{product.asin}</span>
                      {products.length > 2 && (
                        <Link href={without(product.asin)} className="block text-xs underline">
                          Remove<span className="sr-only"> {product.asin}</span>
                        </Link>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.label} className="border-t" style={{ borderColor: "var(--border)" }}>
                    <th scope="row" className="whitespace-nowrap">
                      {row.label}
                    </th>
                    {products.map((product) => (
                      <td key={product.asin} className="break-words">
                        {row.cell(product)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted text-sm">
            Each column shows that product&apos;s latest figures, which may be from different dates
            and sources; the last row says how recent they are. A dash means no source gave the
            figure. Units and revenue a month are estimates.
          </p>
        </section>
      )}
    </div>
  );
}

export default function ComparePage() {
  return (
    <Suspense fallback={<Loading label="Loading the products" />}>
      <Compare />
    </Suspense>
  );
}
