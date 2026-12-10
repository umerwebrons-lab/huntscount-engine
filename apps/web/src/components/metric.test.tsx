import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { Metric, confidenceBand } from "./metric";

afterEach(cleanup);

it("shows the data class and confidence beside a value", () => {
  render(
    <Metric label="Units" metric={{ value: "1200", data_class: "platform_estimate", confidence: 0.45 }} />,
  );
  expect(screen.getByText("1200")).toBeTruthy();
  expect(screen.getByText("Our estimate · Medium confidence")).toBeTruthy();
});

it("shows why a value is missing instead of a number", () => {
  const { container } = render(
    <Metric label="Units" metric={{ value: null, data_class: "observed", unavailable_reason: "No history" }} />,
  );
  expect(screen.getByText("No history")).toBeTruthy();
  expect(container.textContent).not.toContain("0");
});

it("marks demo data and bands confidence", () => {
  render(<Metric label="Price" metric={{ value: "9.99", data_class: "mock" }} />);
  expect(screen.getByText("DEMO")).toBeTruthy();
  expect([confidenceBand(0.7), confidenceBand(0.69), confidenceBand(0.44)]).toEqual([
    "High",
    "Medium",
    "Low",
  ]);
});
