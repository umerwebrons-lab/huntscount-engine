import { usd, usdUnit } from "@/lib/decimal";
import { DRIVER_LABELS, driverChange, type Bar } from "@/lib/profit-lab";
import { linear } from "./chart";

type Props = {
  bars: Bar[];
  /** The base case: monthly operating profit when volume is entered, otherwise per unit. */
  base: string;
  monthly: boolean;
};

/**
 * One row per driver: the result when only that driver moves to its conservative value
 * (left number) and to its optimistic value (right number). Bars start at the base case.
 */
export function Tornado({ bars, base, monthly }: Props) {
  const money = monthly ? (v: string) => usd(v, true) : usdUnit;
  const rows = bars.map((bar) => ({
    bar,
    low: (monthly ? bar.profit_low : bar.cm2_low) ?? bar.cm2_low,
    high: (monthly ? bar.profit_high : bar.cm2_high) ?? bar.cm2_high,
  }));
  const centre = Number(base);
  const values = rows.flatMap((r) => [Number(r.low), Number(r.high)]);
  const min = Math.min(centre, ...values);
  const max = Math.max(centre, ...values);
  const pad = (max - min || 1) * 0.02;
  const at = linear(min - pad, max + pad, 0, 100);

  const segment = (value: string) => {
    const v = Number(value);
    if (v === centre) return null;
    const better = v > centre;
    return (
      <div
        className="absolute inset-y-0"
        style={{
          left: `${at(Math.min(v, centre))}%`,
          width: `max(2px, ${Math.abs(at(v) - at(centre))}%)`,
          background: better ? "var(--viz-1)" : "var(--viz-worse)",
          borderRadius: v > centre ? "0 4px 4px 0" : "4px 0 0 4px",
        }}
      />
    );
  };

  return (
    <div>
      <ul className="muted mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        <li className="flex items-center gap-1.5">
          <span className="swatch" style={{ background: "var(--viz-worse)" }} />
          Worse than the base case
        </li>
        <li className="flex items-center gap-1.5">
          <span className="swatch" style={{ background: "var(--viz-1)" }} />
          Better than the base case
        </li>
        <li>
          Base case {money(base)}
          {monthly ? " a month" : " a unit"}
        </li>
      </ul>
      <table className="w-full text-sm">
        <caption className="sr-only">
          Result when one input at a time moves to its conservative and its optimistic value
        </caption>
        <thead className="muted text-left">
          <tr>
            <th className="py-1 pr-3 font-normal">Input and range tested</th>
            <th className="pr-2 text-right font-normal">Conservative</th>
            <th className="w-[38%] font-normal" aria-hidden="true" />
            <th className="pl-2 text-right font-normal">Optimistic</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ bar, low, high }) => (
            <tr key={bar.driver} className="hover:bg-[var(--surface)]">
              <th scope="row" className="py-1 pr-3 text-left font-normal">
                {DRIVER_LABELS[bar.driver] ?? bar.driver}{" "}
                <span className="muted whitespace-nowrap">
                  {driverChange(bar.driver, bar.low_delta)} to{" "}
                  {driverChange(bar.driver, bar.high_delta)}
                </span>
              </th>
              <td className="pr-2 text-right whitespace-nowrap">{money(low)}</td>
              <td aria-hidden="true">
                <div className="relative h-3.5">
                  {segment(low)}
                  {segment(high)}
                  <div
                    className="absolute inset-y-[-4px] w-px"
                    style={{ left: `${at(centre)}%`, background: "var(--viz-axis)" }}
                  />
                </div>
              </td>
              <td className="pl-2 text-right whitespace-nowrap">{money(high)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
