import type { paths } from "./schema";

// Filters live in the page address under the same names the API uses, so a filtered page
// can be shared, and the filter form works as a plain form before scripts load.

export type Query = NonNullable<paths["/api/products"]["get"]["parameters"]["query"]>;

export const LISTS = ["category", "pattern", "colour", "size"] as const;

export const SORTS = {
  featured: "Featured",
  price_up: "Price: low to high",
  price_down: "Price: high to low",
} as const;

const isSort = (value: string | null): value is keyof typeof SORTS =>
  value !== null && Object.hasOwn(SORTS, value);

/** Read filters from the address. Anything the API would refuse is dropped, not passed on. */
export function readFilters(search: URLSearchParams): Query {
  const query: Query = {};
  const words = search.get("q")?.trim().slice(0, 80);
  if (words) query.q = words;
  for (const name of LISTS) {
    const values = search.getAll(name).filter(Boolean);
    if (values.length > 0) query[name] = values;
  }
  const price = search.get("max_price") ?? "";
  if (/^[1-9]\d{0,7}$/.test(price)) query.max_price = Number(price);
  if (search.get("in_stock") === "true") query.in_stock = true;
  const sort = search.get("sort");
  if (isSort(sort) && sort !== "featured") query.sort = sort;
  return query;
}

/** Add or remove one value of a filter that allows several. */
export function toggle(search: URLSearchParams, name: string, value: string) {
  const values = search.getAll(name);
  const next = new URLSearchParams(search);
  next.delete(name);
  for (const other of values) if (other !== value) next.append(name, other);
  if (!values.includes(value)) next.append(name, value);
  return next;
}

/** Set a filter that has one value. Null removes it. */
export function set(search: URLSearchParams, name: string, value: string | null) {
  const next = new URLSearchParams(search);
  if (value) next.set(name, value);
  else next.delete(name);
  return next;
}

/** Keep only the search words and the sort order. */
export function clear(search: URLSearchParams) {
  const next = new URLSearchParams();
  for (const name of ["q", "sort"]) {
    const value = search.get(name);
    if (value) next.set(name, value);
  }
  return next;
}
