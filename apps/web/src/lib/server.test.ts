import { describe, expect, it } from "vitest";
import { isSameOrigin, proxyPath } from "./server";

const req = (headers: Record<string, string>) =>
  ({ headers: new Headers(headers) }) as unknown as Request;

describe("isSameOrigin", () => {
  it("accepts a matching origin only", () => {
    expect(isSameOrigin(req({ origin: "http://app.test", host: "app.test" }))).toBe(true);
    expect(isSameOrigin(req({ origin: "http://evil.test", host: "app.test" }))).toBe(false);
    expect(isSameOrigin(req({ origin: "null", host: "app.test" }))).toBe(false);
    expect(isSameOrigin(req({ host: "app.test" }))).toBe(false);
  });
});

describe("proxyPath", () => {
  it("blocks traversal and sign-in endpoints", () => {
    expect(proxyPath(["members", "abc-123"])).toBe("members/abc-123");
    expect(proxyPath(["providers", "usitc_hts", "test"])).toBe("providers/usitc_hts/test");
    expect(proxyPath(["a.b"])).toBeNull();
    expect(proxyPath(["a b"])).toBeNull();
    expect(proxyPath(["..", "docs"])).toBeNull();
    expect(proxyPath(["a%2F.."])).toBeNull();
    expect(proxyPath(["auth", "dev", "login"])).toBeNull();
  });
});
