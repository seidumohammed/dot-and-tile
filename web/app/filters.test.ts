import { describe, expect, it } from "vitest";
import { clear, readFilters, set, toggle } from "./filters";

const from = (text: string) => new URLSearchParams(text);

describe("readFilters", () => {
  it("reads every filter", () => {
    const text =
      "q=+mug+&pattern=night-bus&pattern=kite-tail&max_price=5000&in_stock=true&sort=price_up";
    expect(readFilters(from(text))).toEqual({
      q: "mug",
      pattern: ["night-bus", "kite-tail"],
      max_price: 5000,
      in_stock: true,
      sort: "price_up",
    });
  });

  it("ignores the empty fields a plain form sends", () => {
    expect(readFilters(from("q=&max_price=&sort=featured&pattern="))).toEqual({});
  });

  it.each(["max_price=-5", "max_price=1e9", "max_price=0", "sort=luck", "sort=toString", "in_stock=no"])(
    "drops %s, which the API would refuse",
    (text) => expect(readFilters(from(text))).toEqual({}),
  );

  it("cuts a very long search", () => {
    expect(readFilters(from(`q=${"a".repeat(500)}`)).q).toHaveLength(80);
  });
});

describe("changing filters", () => {
  it("adds and removes one of several values", () => {
    const both = toggle(from("q=mug&pattern=a"), "pattern", "b");
    expect(both.toString()).toBe("q=mug&pattern=a&pattern=b");
    expect(toggle(both, "pattern", "a").toString()).toBe("q=mug&pattern=b");
  });

  it("sets and removes a single value", () => {
    expect(set(from("max_price=1"), "max_price", "2").toString()).toBe("max_price=2");
    expect(set(from("max_price=1"), "max_price", null).toString()).toBe("");
  });

  it("clears filters but keeps the search and the order", () => {
    expect(clear(from("q=mug&pattern=a&in_stock=true&sort=price_up")).toString()).toBe(
      "q=mug&sort=price_up",
    );
  });
});
