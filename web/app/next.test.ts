import { describe, expect, it } from "vitest";
import { safeNext, signInAddress } from "./next";

describe("safeNext", () => {
  it.each(["/basket", "/products/tee-night-bus?size=M&colour=ink", "/"])("keeps %s", (path) =>
    expect(safeNext(path)).toBe(path),
  );

  it.each([
    null,
    "",
    "basket",
    "https://elsewhere.example",
    "//elsewhere.example",
    "/\\elsewhere.example",
    "/\t/elsewhere.example",
    "\\\\elsewhere.example",
    "javascript:alert(1)",
    "//[",
  ])("does not leave the shop for %j", (path) => expect(safeNext(path)).toBe("/account"));

  it("reads what signInAddress writes", () => {
    const address = signInAddress("/products/mug?size=300+ml&view=close", "mug");
    const search = new URL(address, "https://shop.invalid").searchParams;
    expect(safeNext(search.get("next"))).toBe("/products/mug?size=300+ml&view=close");
    expect(search.get("save")).toBe("mug");
  });
});
