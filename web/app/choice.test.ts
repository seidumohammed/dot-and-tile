import { describe, expect, it } from "vitest";
import type { Product } from "./api.server";
import { linkWith, priceText, readChoice, stockText, type Variant } from "./choice";
import { cedis } from "./money";

function variant(size: string, colour: string | null, extra: Partial<Variant> = {}): Variant {
  return {
    sku: `${size}-${colour}`,
    size,
    colour,
    price: 14000,
    availability: "in_stock",
    left: null,
    ...extra,
  };
}

const tee = {
  colours: [
    { slug: "white", name: "White", swatch: "#fff" },
    { slug: "ink", name: "Ink", swatch: "#000" },
  ],
  sizes: ["S", "M"],
  variants: [
    variant("S", "white"),
    variant("M", "white", { availability: "low", left: 3 }),
    variant("S", "ink"),
    variant("M", "ink", { price: 15000, availability: "sold_out" }),
  ],
} as Product;

const mug = {
  colours: [],
  sizes: ["300 ml", "450 ml"],
  variants: [variant("300 ml", null), variant("450 ml", null)],
} as unknown as Product;

const choose = (product: Product, text: string) => readChoice(product, new URLSearchParams(text));

describe("cedis", () => {
  it.each([
    [6000, "GH₵\u00a060"],
    [6050, "GH₵\u00a060.50"],
    [6005, "GH₵\u00a060.05"],
    [123456700, "GH₵\u00a01,234,567"],
  ])("shows %i pesewas", (pesewas, text) => expect(cedis(pesewas)).toBe(text));
});

describe("readChoice", () => {
  it("starts with the first colour and no size", () => {
    expect(choose(tee, "")).toEqual({ colour: "white", size: null, variant: null });
  });

  it("finds the version for a size and colour", () => {
    expect(choose(tee, "size=M&colour=ink").variant?.sku).toBe("M-ink");
  });

  it("works for items with no colours", () => {
    expect(choose(mug, "size=300+ml").variant?.sku).toBe("300 ml-null");
  });

  it("chooses the size when there is only one", () => {
    const poster = { colours: [], sizes: ["A3"], variants: [variant("A3", null)] };
    expect(choose(poster as unknown as Product, "").variant?.sku).toBe("A3-null");
  });

  it("ignores values the product does not have", () => {
    expect(choose(tee, "size=XXXL&colour=tartan")).toEqual({
      colour: "white",
      size: null,
      variant: null,
    });
  });
});

describe("linkWith", () => {
  it("changes one part and keeps the rest", () => {
    const search = new URLSearchParams("size=M&colour=ink");
    expect(linkWith(search, { size: "S" })).toBe("?size=S&colour=ink");
    expect(linkWith(search, { size: null, colour: null })).toBe("");
  });
});

describe("what the shopper reads", () => {
  it("says From only when prices differ in the chosen colour", () => {
    expect(priceText(tee, choose(tee, ""))).toBe("GH₵\u00a0140");
    expect(priceText(tee, choose(tee, "colour=ink"))).toBe("From GH₵\u00a0140");
    expect(priceText(tee, choose(tee, "colour=ink&size=M"))).toBe("GH₵\u00a0150");
  });

  it("describes stock", () => {
    expect(stockText(choose(tee, "")).tone).toBe("ask");
    expect(stockText(choose(tee, "size=S")).text).toBe("In stock");
    expect(stockText(choose(tee, "size=M")).text).toBe("Only 3 left in M");
    expect(stockText(choose(tee, "size=M&colour=ink")).text).toBe("Sold out in M");
  });
});
