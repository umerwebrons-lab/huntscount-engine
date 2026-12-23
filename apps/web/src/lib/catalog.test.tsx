import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { HistoryChart } from "@/components/charts/history";
import {
  NO_FILTERS,
  PRESETS,
  age,
  amazonConnected,
  blankSnapshot,
  day,
  decodeFile,
  figureNote,
  filterProblems,
  firstDirection,
  isFiltered,
  labPrefill,
  movement,
  parseAsins,
  productQuery,
  series,
  show,
  snapshotBody,
  snapshotProblems,
  todayUtc,
  type Product,
  type Snapshot,
} from "./catalog";
import { EMPTY } from "./profit-lab";

afterEach(cleanup);

const snapshot = (patch: Partial<Snapshot>): Snapshot => ({
  id: 1,
  observed_on: "2026-12-01",
  source: "csv_import",
  source_label: "Tool export",
  price: null,
  rating: null,
  review_count: null,
  bsr: null,
  monthly_sales: null,
  monthly_revenue: null,
  seller_count: null,
  ...patch,
});

const PRODUCT: Product = {
  asin: "B0AAAAAAA1",
  marketplace: "US",
  title: "Garlic Press Pro",
  brand: "Zest",
  category: "Kitchen & Dining",
  note: "",
  weight_lb: "0.6",
  length_in: "8",
  width_in: null,
  height_in: null,
  price: "19.99",
  rating: "4.5",
  review_count: 1240,
  bsr: 3210,
  monthly_sales: 900,
  monthly_revenue: "17991.00",
  seller_count: 3,
  revenue_per_review: "14.51",
  figures: {},
  observed_on: "2026-12-01",
  watchlists: [],
  updated_at: "2026-12-01T10:00:00Z",
};

describe("showing figures", () => {
  it("formats each kind of figure and never turns a missing one into zero", () => {
    expect(show("price", "19.99")).toBe("$19.99");
    expect(show("monthly_revenue", "17991.00")).toBe("$17,991.00");
    expect(show("bsr", 3210)).toBe("#3,210");
    expect(show("review_count", 1240)).toBe("1,240");
    expect(show("rating", "4.5")).toBe("4.5");
    expect(show("price", null)).toBe("—");
    expect(show("review_count", 0)).toBe("0");
  });

  it("says where a figure came from and what kind it is", () => {
    const note = figureNote({
      on: "2026-12-01",
      source: "csv_import",
      label: "Tool export",
      data_class: "provider_estimate",
    });
    expect(note).toBe("Tool export, Dec 1, 2026; an estimate, not a measured figure");
  });

  it("reads dates as calendar days in every time zone", () => {
    expect(day("2026-01-01")).toBe("Jan 1, 2026");
    expect(todayUtc(new Date("2026-12-23T23:30:00-05:00"))).toBe("2026-12-24");
    expect(age("2026-11-23", "2026-12-23")).toBe(30);
    expect(age("2026-12-23", "2026-12-23")).toBe(0);
  });
});

describe("explorer filters", () => {
  it("builds a query from only the filters that are set", () => {
    const form = { ...NO_FILTERS, q: " garlic press ", maxReviews: "200", minRevenue: "5000.50" };
    expect(productQuery(form, "revenue_per_review", "desc", 50, 0)).toBe(
      "q=garlic+press&max_reviews=200&min_revenue=5000.50&sort=revenue_per_review&dir=desc&limit=50",
    );
    expect(productQuery(NO_FILTERS, "updated", "desc", 50, 100)).toBe(
      "sort=updated&dir=desc&limit=50&offset=100",
    );
    expect(productQuery({ ...NO_FILTERS, category: "Home & Kitchen" }, "asin", "asc", 50, 0)).toContain(
      "category=Home+%26+Kitchen",
    );
  });

  it("reports a filter that is not a number instead of sending it", () => {
    const issues = filterProblems({
      ...NO_FILTERS,
      minPrice: "abc",
      maxReviews: "1.5",
      minRating: "6",
      maxBsr: "0",
      maxSellers: "-1",
    });
    expect(issues).toEqual({
      minPrice: "Enter a number",
      maxReviews: "Enter a whole number",
      minRating: "Enter 0 to 5",
      maxBsr: "A rank starts at 1",
      maxSellers: "Enter a whole number",
    });
    expect(filterProblems({ ...NO_FILTERS, q: "anything; goes", minPrice: "12.50" })).toEqual({});
  });

  it("knows when any filter is set, and sorts names upward and figures best first", () => {
    expect(isFiltered(NO_FILTERS)).toBe(false);
    expect(isFiltered({ ...NO_FILTERS, watchlist: "x" })).toBe(true);
    expect(firstDirection("title")).toBe("asc");
    expect(firstDirection("bsr")).toBe("asc");
    expect(firstDirection("revenue")).toBe("desc");
  });

  it("offers presets whose description matches exactly what they set", () => {
    for (const preset of PRESETS) {
      expect(filterProblems({ ...NO_FILTERS, ...preset.filters })).toEqual({});
      for (const value of Object.values(preset.filters)) {
        expect(preset.sets.replace(/,/g, "")).toContain(value);
      }
    }
  });
});

describe("history", () => {
  const history = [
    snapshot({ id: 1, observed_on: "2026-12-01", price: "21.99", bsr: 5000 }),
    snapshot({ id: 2, observed_on: "2026-12-08", price: "19.99" }),
    snapshot({ id: 3, observed_on: "2026-12-08", price: "18.49", source_label: "Entered by hand" }),
    snapshot({ id: 4, observed_on: "2026-12-15", review_count: 40 }),
  ];

  it("takes one value a date, the later entry winning, and skips dates without the figure", () => {
    expect(series(history, "price")).toEqual([
      { date: "2026-12-01", value: 21.99, label: "Tool export" },
      { date: "2026-12-08", value: 18.49, label: "Entered by hand" },
    ]);
    expect(series(history, "bsr")).toHaveLength(1);
    expect(series(history, "seller_count")).toEqual([]);
  });

  it("describes the movement between the first and latest reading", () => {
    expect(movement(series(history, "price"), "price")).toBe(
      "Down from $21.99 on Dec 1, 2026 to $18.49 on Dec 8, 2026.",
    );
    expect(movement(series(history, "bsr"), "bsr")).toBe("");
    const flat = [
      { date: "2026-12-01", value: 5, label: "a" },
      { date: "2026-12-02", value: 5, label: "a" },
    ];
    expect(movement(flat, "seller_count")).toBe("Unchanged: 5 on Dec 1, 2026 and 5 on Dec 2, 2026.");
  });

  it("draws the readings and reads each one out from the keyboard", () => {
    render(
      <HistoryChart
        name="Price"
        points={series(history, "price")}
        format={(value) => show("price", value)}
        tick={(value) => `$${value}`}
      />,
    );
    expect(screen.getByRole("img", { name: "Line chart of Price over time" })).toBeTruthy();
    const group = screen.getByRole("group");
    fireEvent.keyDown(group, { key: "ArrowRight" });
    expect(screen.getByRole("status").textContent).toBe("Dec 1, 2026$21.99Tool export");
    fireEvent.keyDown(group, { key: "ArrowRight" });
    fireEvent.keyDown(group, { key: "ArrowRight" });
    expect(screen.getByRole("status").textContent).toBe("Dec 8, 2026$18.49Entered by hand");
    fireEvent.keyDown(group, { key: "Escape" });
    expect(screen.queryByRole("status")).toBeNull();
  });
});

describe("recording figures by hand", () => {
  it("sends only what was typed, money as text and counts as numbers", () => {
    const form = { ...blankSnapshot("2026-12-23"), price: " 13.49 ", review_count: "236", rating: "4.4" };
    expect(snapshotProblems(form)).toEqual({});
    expect(snapshotBody(form)).toEqual({
      observed_on: "2026-12-23",
      source_label: "Entered by hand",
      price: "13.49",
      rating: "4.4",
      review_count: 236,
    });
  });

  it("refuses values the server would refuse, and an empty reading", () => {
    expect(snapshotProblems(blankSnapshot("2026-12-23"))).toEqual({ any: "Enter at least one figure" });
    const bad = {
      ...blankSnapshot("2026-12-23"),
      price: "1.999",
      rating: "5.1",
      review_count: "12.5",
      bsr: "0",
      monthly_revenue: "$5",
    };
    expect(snapshotProblems(bad)).toEqual({
      price: "Enter an amount such as 19.99",
      rating: "Enter 0 to 5",
      review_count: "Enter a whole number",
      bsr: "Enter a whole number from 1",
      monthly_revenue: "Enter an amount such as 19.99",
    });
  });
});

describe("handing over and reading in", () => {
  it("starts a Profit Lab form from what the catalog knows and leaves costs empty", () => {
    const form = labPrefill(PRODUCT);
    expect(form).toEqual({
      ...EMPTY,
      product: "Garlic Press Pro",
      price: "19.99",
      lengthIn: "8",
      weightLb: "0.6",
    });
    expect(form.manufacturing).toBe("");
    expect(labPrefill({ ...PRODUCT, title: "", price: null }).product).toBe("B0AAAAAAA1");
  });

  it("offers Amazon only once the workspace has stored its own credentials", () => {
    expect(amazonConnected([])).toBe(false);
    expect(amazonConnected([{ key: "amazon_sp_api", state: "awaiting_credentials" }])).toBe(false);
    expect(amazonConnected([{ key: "usitc_hts", state: "verified_live" }])).toBe(false);
    for (const state of ["unverified", "failing", "verified_live"]) {
      expect(amazonConnected([{ key: "amazon_sp_api", state }])).toBe(true);
    }
  });

  it("keeps well-formed ASINs from a compare link, each once, at most six", () => {
    expect(parseAsins("b0aaaaaaa1, B0AAAAAAA2,B0AAAAAAA1,nope,<script>")).toEqual([
      "B0AAAAAAA1",
      "B0AAAAAAA2",
    ]);
    const many = Array.from({ length: 9 }, (_, i) => `B0AAAAAAA${i}`).join(",");
    expect(parseAsins(many)).toHaveLength(6);
    expect(parseAsins("")).toEqual([]);
  });

  it("reads a file as UTF-8, UTF-16 or Windows Latin text", () => {
    const utf8 = new TextEncoder().encode("ASIN,Title\nB0AAAAAAA1,Café press\n");
    expect(decodeFile(utf8.buffer)).toContain("Café press");
    const latin = new Uint8Array([0x43, 0x61, 0x66, 0xe9]);
    expect(decodeFile(latin.buffer)).toBe("Café");
    const utf16 = new Uint8Array([0xff, 0xfe, 0x41, 0x00, 0x42, 0x00]);
    expect(decodeFile(utf16.buffer)).toBe("AB");
  });
});
