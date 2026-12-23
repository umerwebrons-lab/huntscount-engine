import { afterEach, describe, expect, it, vi } from "vitest";
import {
  BLANK_MISSION,
  byStage,
  canRestart,
  changeLines,
  constraintLines,
  describeEvent,
  duration,
  followRun,
  isFinished,
  meters,
  missionBody,
  missionProblems,
  parseFrame,
  priceBand,
  range,
  splitWords,
  takeFrames,
  type MissionForm,
  type RunEvent,
  type Step,
} from "./research";

const form = (patch: Partial<MissionForm>): MissionForm => ({
  ...BLANK_MISSION,
  name: "Kitchen under 15k",
  capital: "15000",
  margin: "18",
  ...patch,
});

describe("the mission form", () => {
  it("accepts a filled form and names what is wrong with a bad one", () => {
    expect(missionProblems(form({}))).toEqual({});
    expect(missionProblems(BLANK_MISSION)).toEqual({
      name: "Give the mission a name.",
      capital: "Enter the capital you can commit, above zero.",
      margin: "Enter a percentage above 0 and below 100.",
    });
    expect(missionProblems(form({ capital: "0", margin: "100" }))).toHaveProperty("capital");
    expect(missionProblems(form({ margin: "100" }))).toHaveProperty("margin");
    expect(missionProblems(form({ priceMin: "abc" }))).toHaveProperty("priceMin");
    expect(missionProblems(form({ priceMin: "60", priceMax: "18" }))).toEqual({
      priceMax: "The highest price must be above the lowest.",
    });
    expect(missionProblems(form({ keywords: "a\nb\nc\nd\ne\nf" }))).toHaveProperty("keywords");
    expect(missionProblems(form({ keywords: "<script>" }))).toHaveProperty("keywords");
    expect(missionProblems(form({ maxCalls: "501" }))).toHaveProperty("maxCalls");
    expect(missionProblems(form({ maxMinutes: "0" }))).toHaveProperty("maxMinutes");
    expect(missionProblems(form({ maxCalls: "0", maxMinutes: "120" }))).toEqual({});
  });

  it("takes planning figures or leaves them to the defaults", () => {
    expect(
      missionProblems(form({ adsShare: "0", returnRate: "7.5", firstOrderUnits: "300", landedShare: "30" })),
    ).toEqual({});
    expect(
      missionProblems(form({ adsShare: "100", returnRate: "x", firstOrderUnits: "0", landedShare: "0" })),
    ).toEqual({
      adsShare: "A percentage from 0 to below 100, or leave it empty.",
      returnRate: "A percentage from 0 to below 100, or leave it empty.",
      firstOrderUnits: "A whole number from 1 to 1,000,000, or leave it empty.",
      landedShare: "A percentage above 0 and below 100, or leave it empty.",
    });
    expect(missionProblems(form({ firstOrderUnits: "2.5" }))).toHaveProperty("firstOrderUnits");
    expect(missionProblems(form({ firstOrderUnits: "1000001" }))).toHaveProperty("firstOrderUnits");
    expect(missionProblems(form({ landedShare: "100" }))).toHaveProperty("landedShare");
  });

  it("splits search words into tidy, unique sets", () => {
    expect(splitWords(" garlic   press \n\nGarlic press\nlemon squeezer; zester ")).toEqual([
      "garlic press",
      "lemon squeezer",
      "zester",
    ]);
  });

  it("sends money as text, the margin as a rate, and only the limits that were set", () => {
    expect(
      missionBody(
        form({
          name: "  Kitchen   under 15k ",
          margin: "17.5",
          priceMin: "18",
          include: ["Kitchen"],
          exclude: ["Kitchen", "Toys"],
          keywords: "garlic press",
          maxCalls: "10",
        }),
      ),
    ).toEqual({
      name: "Kitchen under 15k",
      depth: "standard",
      constraints: {
        capital_usd: "15000",
        target_margin_after_ads: "0.175",
        price_min: "18",
        price_max: null,
        categories_include: ["Kitchen"],
        categories_exclude: ["Toys"],
        keywords: ["garlic press"],
        risk_tolerance: "medium",
        ads_share: null,
        return_rate: null,
        landed_cost_share: null,
        first_order_units: null,
        allow_regulated: [],
      },
      limits: { provider_calls: 10 },
    });
  });

  it("sends the regulated kinds the mission allows, by rule", () => {
    expect(missionBody(form({ allow: ["toy", "cosmetic"] })).constraints.allow_regulated).toEqual([
      "toy",
      "cosmetic",
    ]);
  });

  it("sends planning figures as rates and the order size as a number", () => {
    const sent = missionBody(
      form({ adsShare: "10", returnRate: "7.5", firstOrderUnits: "300", landedShare: "30", risk: "low" }),
    );
    expect(sent.constraints).toMatchObject({
      risk_tolerance: "low",
      ads_share: "0.1",
      return_rate: "0.075",
      landed_cost_share: "0.3",
      first_order_units: 300,
    });
  });
});

describe("showing a run", () => {
  it("describes constraints and changes in plain words", () => {
    expect(priceBand("18", "60")).toBe("$18.00 to $60.00");
    expect(priceBand(null, "60")).toBe("Up to $60.00");
    expect(priceBand("18", null)).toBe("$18.00 and above");
    expect(priceBand(null, null)).toBe("Any price");
    expect(
      constraintLines({
        capital_usd: "15000",
        target_margin_after_ads: "0.175",
        price_min: "18",
        price_max: "60",
        categories_include: ["Kitchen"],
        categories_exclude: [],
        keywords: ["garlic press", "zester"],
      }),
    ).toEqual([
      { label: "Capital available", value: "$15,000.00" },
      { label: "Target margin after ads", value: "17.5%" },
      { label: "Price band", value: "$18.00 to $60.00" },
      { label: "Categories", value: "Kitchen" },
      { label: "Search words", value: "garlic press; zester" },
    ]);
    // Planning figures appear only when they were chosen; the usual order of results is not named.
    expect(
      constraintLines({
        capital_usd: "15000",
        target_margin_after_ads: "0.18",
        categories_include: [],
        risk_tolerance: "low",
        ads_share: "0.1",
        return_rate: "0.075",
        landed_cost_share: "0.3",
        first_order_units: 1500,
      }).slice(4),
    ).toEqual([
      { label: "Advertising, as a share of sales", value: "10%" },
      { label: "Units returned", value: "7.5%" },
      { label: "Units in a first order", value: "1,500" },
      { label: "Your guess at the landed cost", value: "30% of the price" },
      { label: "Order of results", value: "Cautious" },
    ]);
    expect(
      constraintLines({ capital_usd: "1", target_margin_after_ads: "0.2", risk_tolerance: "medium" }),
    ).toHaveLength(4);
    // A regulated kind the mission allows is named by its rule's label; by its key until that loads.
    const allowing = { capital_usd: "1", target_margin_after_ads: "0.2", allow_regulated: ["toy", "germ_claim"] };
    expect(constraintLines(allowing, { toy: "Toys", germ_claim: "Products that claim to control germs" })[4]).toEqual({
      label: "Regulated kinds allowed",
      value: "Toys, Products that claim to control germs",
    });
    expect(constraintLines(allowing)[4].value).toBe("toy, germ claim");
    expect(constraintLines({ ...allowing, allow_regulated: [] })).toHaveLength(4);
    expect(changeLines({ price_min: "20", price_max: null }, { price_min: "15.00", price_max: "37.50" })).toEqual([
      "Lowest price: $20.00 → $15.00",
      "Highest price: not set → $37.50",
    ]);
  });

  it("words durations, ranges and limits", () => {
    expect(duration(1)).toBe("1 second");
    expect(duration(59)).toBe("59 seconds");
    expect(duration(61)).toBe("2 minutes");
    expect(range(3, 3)).toBe("3");
    expect(range(3, 90, duration)).toBe("3 seconds to 2 minutes");
    const shown = meters({
      budget: { steps: 60, provider_calls: 40, refinements: 1, seconds: 900, usd: "0.00" },
      spent: { steps: 4, provider_calls: 6, refinements: 0, seconds: 5, usd: "0.00" },
    });
    expect(shown.map((m) => m.label)).toEqual(["4 of 60", "6 of 40", "5 seconds of 15 minutes", "0 of 1"]);
  });

  it("groups steps by stage in the order they were planned", () => {
    const step = (position: number, stage: string): Step => ({
      id: String(position),
      position,
      stage,
      kind: stage,
      title: stage,
      critical: true,
      status: "succeeded",
      attempts: 1,
      reused: false,
      output: null,
      error: null,
      started_at: null,
      finished_at: null,
    });
    const groups = byStage([
      step(1, "plan"),
      step(2, "screen"),
      step(3, "screen"),
      step(4, "analyse"),
      step(5, "validate"),
    ]);
    expect(groups.map((g) => [g.label, g.steps.length])).toEqual([
      ["Plan", 1],
      ["Screen", 2],
      ["Score", 1],
      ["Check", 1],
    ]);
  });

  it("knows which runs are over and which can be picked up again", () => {
    expect(isFinished("completed")).toBe(true);
    expect(isFinished("paused")).toBe(false);
    expect(canRestart("failed")).toBe(true);
    expect(canRestart("completed_partial")).toBe(true);
    expect(canRestart("completed")).toBe(false);
  });

  it("turns events into activity lines and leaves the noise out", () => {
    const event = (type: string, payload: Record<string, unknown>): RunEvent => ({
      seq: 1,
      type,
      at: "2026-12-23T10:00:00Z",
      payload,
    });
    expect(describeEvent(event("run.status", { status: "paused", reason: "The limit was reached." }))).toBe(
      "Paused at a limit: The limit was reached.",
    );
    expect(describeEvent(event("step.started", { title: "Screen the catalog", attempt: 2 }))).toBe(
      "Started: Screen the catalog (attempt 2)",
    );
    expect(describeEvent(event("step.completed", { title: "Screen the catalog", summary: "3 of 8 fit." }))).toBe(
      "Done: Screen the catalog. 3 of 8 fit.",
    );
    expect(
      describeEvent(event("step.failed", { title: "Read X", reason: "Busy.", retry: true, retry_in: 2.4 })),
    ).toBe("Failed, trying again in 3 seconds: Read X. Busy.");
    expect(describeEvent(event("budget.updated", { spent: {} }))).toBeNull();
    expect(describeEvent(event("budget.updated", { hit: "steps" }))).toBe("A limit was reached.");
    expect(describeEvent(event("something.new", {}))).toBeNull();
  });
});

describe("the event stream", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("splits text into whole events and keeps the unfinished tail", () => {
    const taken = takeFrames("retry: 2000\n\nid: 1\nevent: run.status\ndata: {}\n\nid: 2\nevent: st");
    expect(taken.frames).toEqual(["retry: 2000", "id: 1\nevent: run.status\ndata: {}"]);
    expect(taken.rest).toBe("id: 2\nevent: st");
    expect(parseFrame(taken.frames[0])).toBeNull();
    expect(parseFrame(taken.frames[1])).toEqual({ event: "run.status", data: "{}" });
    expect(parseFrame(": keep-alive")).toBeNull();
  });

  const frame = (seq: number, type = "step.completed") =>
    `id: ${seq}\nevent: ${type}\ndata: ${JSON.stringify({ run_id: "r", seq, at: "2026-12-23T10:00:00Z", payload: { n: seq } })}\n\n`;

  function streamOf(chunks: string[]): Response {
    const encoder = new TextEncoder();
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
        controller.close();
      },
    });
    return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
  }

  it("reconnects from the last event seen until the run ends, repeating nothing", async () => {
    const answers = [
      // The first connection drops in the middle of an event.
      () => streamOf(["retry: 2000\n\n" + frame(1) + frame(2).slice(0, 20)]),
      // The second is asked for what follows event 1 and replays event 2 whole.
      () => streamOf([frame(2).slice(0, 10), frame(2).slice(10) + frame(3), "event: end\ndata: {}\n\n"]),
    ];
    const asked: (string | null)[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        asked.push(new Headers(init.headers).get("Last-Event-ID"));
        return answers.shift()!();
      }),
    );
    const seen: number[] = [];
    await followRun("org", "run", (event) => seen.push(event.seq), new AbortController().signal, 1);
    expect(seen).toEqual([1, 2, 3]);
    expect(asked).toEqual(["0", "1"]);
  });

  it("stops at once when the run cannot be read", async () => {
    const fetcher = vi.fn(async () => new Response("{}", { status: 404 }));
    vi.stubGlobal("fetch", fetcher);
    await followRun("org", "run", () => undefined, new AbortController().signal, 1);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
