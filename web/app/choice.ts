import type { Product } from "./api.server";
import { cedis } from "./money";

// The shopper's choice lives in the page address, not in the browser's memory. It can be
// shared, the back button works, and the page works before any script has loaded.

export type Variant = Product["variants"][number];

export type Choice = {
  colour: string | null;
  size: string | null;
  variant: Variant | null;
};

/** Read the choice from the address, ignoring anything the product does not have. */
export function readChoice(product: Product, search: URLSearchParams): Choice {
  const asked = search.get("colour");
  const known = product.colours.find((colour) => colour.slug === asked);
  const colour = (known ?? product.colours[0])?.slug ?? null;
  const only = product.sizes.length === 1 ? product.sizes[0] : undefined;
  const size = product.sizes.find((name) => name === search.get("size")) ?? only ?? null;
  return { colour, size, variant: size ? findVariant(product, colour, size) : null };
}

export function findVariant(product: Product, colour: string | null, size: string) {
  return product.variants.find((v) => v.size === size && v.colour === colour) ?? null;
}

/** Make a link that changes one part of the choice and keeps the rest. */
export function linkWith(search: URLSearchParams, change: Record<string, string | null>) {
  const next = new URLSearchParams(search);
  for (const [key, value] of Object.entries(change)) {
    if (value === null) next.delete(key);
    else next.set(key, value);
  }
  const text = next.toString();
  return text ? `?${text}` : "";
}

export function priceText(product: Product, choice: Choice): string {
  if (choice.variant) return cedis(choice.variant.price);
  const prices = product.variants
    .filter((v) => v.colour === choice.colour)
    .map((v) => v.price);
  const lowest = Math.min(...prices);
  return Math.max(...prices) > lowest ? `From ${cedis(lowest)}` : cedis(lowest);
}

export type Stock = { tone: "good" | "low" | "none" | "ask"; text: string };

export function stockText({ variant }: Choice): Stock {
  if (!variant) return { tone: "ask", text: "Choose a size to see what is in stock." };
  if (variant.availability === "sold_out") {
    return { tone: "none", text: `Sold out in ${variant.size}` };
  }
  if (variant.availability === "low") {
    return { tone: "low", text: `Only ${variant.left} left in ${variant.size}` };
  }
  return { tone: "good", text: "In stock" };
}
