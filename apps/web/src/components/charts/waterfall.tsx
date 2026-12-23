import { percent, usdUnit } from "@/lib/decimal";
import type { UnitOut } from "@/lib/profit-lab";
import { linear } from "./chart";

export type Step = {
  key: string;
  label: string;
  /** Where the bar starts and ends, in dollars per unit. */
  from: number;
  to: number;
  amount: string;
  share: string | null;
  total: boolean;
};

/**
 * Price, then each cost taken off it in turn, with the two contribution subtotals.
 * Lines with no cost are left out. Positions are for drawing only; amounts are the server's.
 */
export function steps(unit: UnitOut): Step[] {
  const out: Step[] = [];
  let running = 0;
  const total = (key: string, label: string, amount: string, share: string | null) =>
    out.push({ key, label, from: 0, to: Number(amount), amount, share, total: true });

  for (const line of unit.breakdown) {
    const value = Number(line.amount);
    if (line.key === "price") {
      total("price", line.label, line.amount, null);
      running = value;
      continue;
    }
    if (line.key === "ads") {
      total("cm1", "Contribution before ads", unit.precise.contribution_pre_ad, null);
    }
    if (value === 0) continue;
    out.push({
      key: line.key,
      label: line.label,
      from: running,
      to: running + value,
      amount: line.amount,
      share: line.share_of_price,
      total: false,
    });
    running += value;
  }
  total(
    "cm2",
    "Contribution after ads",
    unit.precise.contribution_after_ad,
    unit.margin_after_ad,
  );
  return out;
}

/** Where each dollar of the price goes. The table is the chart: every bar sits beside its number. */
export function Waterfall({ unit }: { unit: UnitOut }) {
  const rows = steps(unit);
  const low = Math.min(0, ...rows.flatMap((r) => [r.from, r.to]));
  const high = Math.max(...rows.flatMap((r) => [r.from, r.to]), 0.01);
  const at = linear(low, high, 0, 100);

  return (
    <table className="w-full text-sm">
      <caption className="sr-only">
        Selling price, each cost taken off it, and the contribution left per unit
      </caption>
      <thead className="muted text-left">
        <tr>
          <th className="py-1 pr-3 font-normal">Per unit</th>
          <th className="w-[45%] font-normal" aria-hidden="true" />
          <th className="pl-3 text-right font-normal">Amount</th>
          <th className="pl-3 text-right font-normal whitespace-nowrap">Of price</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const left = at(Math.min(row.from, row.to));
          const width = Math.abs(at(row.to) - at(row.from));
          const negative = row.total && row.to < 0;
          return (
            <tr
              key={row.key}
              className={`hover:bg-[var(--surface)] ${row.total ? "font-semibold" : ""}`}
              style={row.key === "cm1" || row.key === "cm2" ? { borderTop: "1px solid var(--border)" } : undefined}
            >
              <th scope="row" className="py-1 pr-3 text-left font-[inherit]">
                {row.label}
              </th>
              <td aria-hidden="true">
                <div className="relative h-3.5">
                  {low < 0 && (
                    <div
                      className="absolute inset-y-[-4px] w-px"
                      style={{ left: `${at(0)}%`, background: "var(--viz-axis)" }}
                    />
                  )}
                  <div
                    className="absolute inset-y-0 rounded-[3px]"
                    style={{
                      left: `${left}%`,
                      width: `max(2px, ${width}%)`,
                      background: negative
                        ? "var(--viz-worse)"
                        : row.total
                          ? "var(--viz-total)"
                          : "var(--viz-1)",
                    }}
                  />
                </div>
              </td>
              <td className="pl-3 text-right whitespace-nowrap">{usdUnit(row.amount)}</td>
              <td className="muted pl-3 text-right whitespace-nowrap">
                {row.share === null ? "" : percent(row.share.replace("-", ""))}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
