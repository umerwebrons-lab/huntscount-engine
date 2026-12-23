/** Decimal strings as typed by a person. Maths stays on the server; this only reshapes text. */

const NUMBER = /^\d+(\.\d+)?$/;
const MINUS = "\u2212";

/** True for a plain non-negative decimal such as "12" or "0.35". */
export function isAmount(value: string): boolean {
  return NUMBER.test(value.trim());
}

/** Moves the decimal point without floating point: shift("12.5", -2) is "0.125". */
export function shift(value: string, places: number): string {
  const text = value.trim();
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = (negative ? text.slice(1) : text).split(".");
  let digits = whole + fraction;
  let point = whole.length + places;
  if (point <= 0) {
    digits = "0".repeat(1 - point) + digits;
    point = 1;
  } else if (point > digits.length) {
    digits = digits + "0".repeat(point - digits.length);
  }
  const head = digits.slice(0, point).replace(/^0+(?=\d)/, "");
  const tail = digits.slice(point).replace(/0+$/, "");
  const result = tail ? `${head}.${tail}` : head;
  return negative && /[1-9]/.test(result) ? `-${result}` : result;
}

/** Exact sum of decimal strings. */
export function add(...values: string[]): string {
  const places = Math.max(0, ...values.map((v) => (v.split(".")[1] ?? "").length));
  const total = values.reduce((sum, v) => sum + BigInt(shift(v, places)), BigInt(0));
  return shift(total.toString(), -places);
}

/** "12" percent becomes the rate "0.12". */
export const percentToRate = (percent: string) => shift(percent, -2);

/** The rate "0.12" becomes "12" percent. */
export const rateToPercent = (rate: string) => shift(rate, 2);

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const wholeMoney = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const compactMoney = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});
const count = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

const minus = (text: string) => text.replace("-", MINUS);

/** Display only: the server already rounded the value. */
export function usd(value: string | number, whole = false): string {
  const number = Number(value);
  return minus((whole ? wholeMoney : money).format(number === 0 ? 0 : number));
}

/** Axis labels: whole dollars, or shortened ($15K) when the axis asks for it. */
export function usdAxis(value: number, short: boolean): string {
  return minus((short ? compactMoney : wholeMoney).format(value));
}

/**
 * A per-unit amount at the server's precision: cents when that is exact, otherwise four places.
 * Nothing is rounded here, so the figure always matches the server's.
 */
export function usdUnit(value: string): string {
  const negative = value.startsWith("-");
  const [whole, fraction = ""] = (negative ? value.slice(1) : value).split(".");
  const trimmed = fraction.replace(/0+$/, "");
  const cents = trimmed.padEnd(trimmed.length > 2 ? 4 : 2, "0");
  const zero = !/[1-9]/.test(whole + cents);
  return `${negative && !zero ? MINUS : ""}$${count.format(Number(whole))}.${cents}`;
}

export function percent(rate: string | number, places = 1): string {
  return minus(`${(Number(rate) * 100).toFixed(places)}%`);
}

export function units(value: string | number): string {
  return minus(count.format(Number(value)));
}
