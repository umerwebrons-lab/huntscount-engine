import type { Page } from "@playwright/test";

/** A catalog and fee tables for tests of what a mission finds. */

export const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);

export const HEADER =
  "ASIN,Product Name,Brand,Category,Price,Rating,Reviews,BSR,Monthly Sales,Monthly Revenue,Sellers,Weight,Length,Width,Height";
export const KITCHEN = "Kitchen & Dining";
export const MAPPING = {
  asin: "ASIN",
  title: "Product Name",
  brand: "Brand",
  category: "Category",
  price: "Price",
  rating: "Rating",
  review_count: "Reviews",
  bsr: "BSR",
  monthly_sales: "Monthly Sales",
  monthly_revenue: "Monthly Revenue",
  seller_count: "Sellers",
  weight_lb: "Weight",
  length_in: "Length",
  width_in: "Width",
  height_in: "Height",
};

// Fee tables small enough to work by hand, in force on any date. They are the test's own:
// nothing here claims to be Amazon's rates.
export const TABLES = [
  {
    kind: "fba_fulfilment",
    name: "Test fulfilment fees",
    data: {
      dimensional_divisor: "139",
      size_tiers: [
        {
          key: "standard",
          label: "Standard",
          max_weight_lb: "20",
          max_longest_in: "18",
          max_median_in: "14",
          max_shortest_in: "8",
        },
        { key: "bulky", label: "Bulky", max_weight_lb: "50", storage_class: "oversize" },
      ],
      rates: [
        { size_tier: "standard", weight_max_lb: "1", fee: "4.00" },
        { size_tier: "standard", weight_max_lb: "20", fee: "6.00" },
        { size_tier: "bulky", fee: "16.00" },
      ],
    },
  },
  {
    kind: "referral",
    name: "Test referral fees",
    data: {
      categories: [
        ["home_kitchen", "Home and Kitchen"],
        ["everything_else", "Everything"],
      ].map(([key, label]) => ({ key, label, tiers: [{ up_to: null, rate: "0.15" }], minimum: "0.30" })),
    },
  },
  {
    kind: "storage",
    name: "Test storage fees",
    data: {
      rates: ["standard", "oversize"].map((storage_class) => ({
        storage_class,
        months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        per_cubic_foot: "1.728",
      })),
    },
  },
];

/**
 * Gives the open workspace the test's fee tables and loads the files into its catalog.
 * Returns the status of each request, tables first.
 */
export function seed(page: Page, files: { content: string; on: string }[]): Promise<number[]> {
  return page.evaluate(
    async ({ tables, files, mapping }) => {
      const headers = { "Content-Type": "application/json", "X-Org-Id": localStorage.getItem("hs-org") ?? "" };
      const statuses: number[] = [];
      for (const table of tables) {
        const response = await fetch("/api/proxy/reference-tables", {
          method: "POST",
          headers,
          body: JSON.stringify({
            ...table,
            version: "test",
            effective_from: "2020-01-01",
            source_url: "https://example.com/fees",
          }),
        });
        statuses.push(response.status);
      }
      for (const file of files) {
        const response = await fetch("/api/proxy/imports", {
          method: "POST",
          headers,
          body: JSON.stringify({
            filename: "products.csv",
            content: file.content,
            mapping,
            source_label: "Tool export",
            observed_on: file.on,
          }),
        });
        statuses.push(response.status);
      }
      return statuses;
    },
    { tables: TABLES, files, mapping: MAPPING },
  );
}
