import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import type { Listing } from "../api.server";
import { clear, set, SORTS, toggle } from "../filters";
import { tile } from "./PatternPicker";
import { ProductGrid } from "./ProductGrid";

const TITLES = {
  category: "Type",
  pattern: "Pattern",
  colour: "Fabric colour",
  size: "Size",
} as const;

type Props = {
  listing: Listing;
  title?: "name" | "pattern";
};

/** The filter form, the choices made so far, and the products. */
export function Results({ listing, title = "name" }: Props) {
  const { products, options } = listing;
  const location = useLocation();
  const navigate = useNavigate();

  // The address changes only when new results arrive. Until then, `wanted` holds what the
  // shopper has ticked. The ref lets a second quick tick build on the first, before the page
  // has been drawn again.
  const [wanted, setWanted] = useState<URLSearchParams | null>(null);
  const latest = useRef<URLSearchParams | null>(null);
  useEffect(() => {
    latest.current = null;
    setWanted(null);
  }, [location]);
  const waiting = wanted !== null;
  const search = wanted ?? new URLSearchParams(location.search);

  const address = (params: URLSearchParams) => {
    const text = params.toString();
    return location.pathname + (text ? `?${text}` : "");
  };
  const go = (change: (search: URLSearchParams) => URLSearchParams) => {
    const next = change(latest.current ?? new URLSearchParams(location.search));
    latest.current = next;
    setWanted(next);
    navigate(address(next), { replace: true, preventScrollReset: true });
  };

  const lists = Object.entries(TITLES).flatMap(([name, heading]) => {
    const choices = options[name as keyof typeof TITLES];
    return choices ? [{ name, heading, choices }] : [];
  });
  const prices = options.max_price ?? [];
  const price = search.get("max_price") ?? "";
  const inStock = search.get("in_stock") === "true";

  const chips = [
    ...lists.flatMap(({ name, choices }) =>
      choices
        .filter(({ value }) => search.getAll(name).includes(value))
        .map(({ value, label }) => ({ label, without: toggle(search, name, value) })),
    ),
    ...prices
      .filter(({ value }) => value === price)
      .map(({ label }) => ({ label, without: set(search, "max_price", null) })),
    ...(inStock ? [{ label: "In stock", without: set(search, "in_stock", null) }] : []),
  ];
  const total = products.length;

  if (total === 0 && chips.length === 0) {
    return (
      <p className="empty" role="status">
        Nothing in the shop matches that. Try fewer words, or pick a type from the menu.
      </p>
    );
  }

  return (
    <div className="results">
      <details className="filters">
        <summary>Filters{chips.length > 0 && ` (${chips.length})`}</summary>
        <form id="filters" action={location.pathname}>
          {search.get("q") && <input type="hidden" name="q" value={search.get("q") ?? ""} />}
          {lists.map(({ name, heading, choices }) => (
            <fieldset key={name}>
              <legend>{heading}</legend>
              {choices.map(({ value, label, count }) => {
                const checked = search.getAll(name).includes(value);
                return (
                  <label key={value}>
                    <input
                      type="checkbox"
                      name={name}
                      value={value}
                      checked={checked}
                      disabled={count === 0 && !checked}
                      onChange={() => go((now) => toggle(now, name, value))}
                    />
                    {name === "pattern" && <span className="print-small" style={tile(value)} />}
                    {label} <span className="count">{count}</span>
                  </label>
                );
              })}
            </fieldset>
          ))}
          <fieldset>
            <legend>Price</legend>
            <label>
              <input
                type="radio"
                name="max_price"
                value=""
                checked={!prices.some(({ value }) => value === price)}
                onChange={() => go((now) => set(now, "max_price", null))}
              />
              Any price
            </label>
            {prices.map(({ value, label, count }) => (
              <label key={value} className="price">
                <input
                  type="radio"
                  name="max_price"
                  value={value}
                  checked={value === price}
                  disabled={count === 0 && value !== price}
                  onChange={() => go((now) => set(now, "max_price", value))}
                />
                {label} <span className="count">{count}</span>
              </label>
            ))}
          </fieldset>
          <fieldset>
            <legend>Stock</legend>
            <label>
              <input
                type="checkbox"
                name="in_stock"
                value="true"
                checked={inStock}
                onChange={() => go((now) => set(now, "in_stock", inStock ? null : "true"))}
              />
              In stock only
            </label>
          </fieldset>
          <noscript>
            <button className="button" type="submit">
              Show results
            </button>
          </noscript>
        </form>
      </details>

      <div>
        <div className="results-top">
          <p role="status">
            {total} {total === 1 ? "product" : "products"}
          </p>
          <label>
            Sort by{" "}
            <select
              name="sort"
              form="filters"
              value={search.get("sort") ?? "featured"}
              onChange={(event) => {
                const { value } = event.currentTarget;
                go((now) => set(now, "sort", value === "featured" ? null : value));
              }}
            >
              {Object.entries(SORTS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {chips.length > 0 && (
          <ul className="chips" aria-label="Filters in use">
            {chips.map(({ label, without }) => (
              <li key={label}>
                <Link to={address(without)} replace preventScrollReset>
                  <span className="unseen">Remove </span>
                  {label}
                  <span aria-hidden="true">×</span>
                </Link>
              </li>
            ))}
            <li>
              <Link className="plain" to={address(clear(search))} replace preventScrollReset>
                Clear all
              </Link>
            </li>
          </ul>
        )}

        {total > 0 ? (
          <div className={waiting ? "is-waiting" : undefined}>
            <ProductGrid products={products} title={title} across={4} />
          </div>
        ) : (
          <p className="empty">Nothing fits all of these filters. Remove one to see more.</p>
        )}
      </div>
    </div>
  );
}
