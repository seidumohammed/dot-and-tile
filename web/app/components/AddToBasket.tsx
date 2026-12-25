import { useEffect, useState } from "react";
import { Link, useFetcher } from "react-router";
import type { Product } from "../api.server";
import type { Choice } from "../choice";
import type { action } from "../routes/basket";

/** True once scripts have loaded. */
export function useScripts() {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return ready;
}

export function AddToBasket({ product, choice }: { product: Product; choice: Choice }) {
  const fetcher = useFetcher<typeof action>();
  const scripts = useScripts();
  const { variant } = choice;
  const busy = fetcher.state !== "idle";
  const soldOut =
    variant?.availability === "sold_out" ||
    product.variants.every(({ availability }) => availability === "sold_out");
  // An answer about another size would be confusing after a new choice.
  const answer = fetcher.data?.sku === (variant?.sku ?? "") && !busy ? fetcher.data : undefined;

  return (
    <fetcher.Form method="post" action="/basket" className="buy">
      <input type="hidden" name="intent" value="add" />
      <input type="hidden" name="sku" value={variant?.sku ?? ""} />
      {/* Without scripts, the form opens the basket. With them, the shopper stays here. */}
      {scripts && <input type="hidden" name="stay" value="yes" />}
      <button className="button" type="submit" disabled={soldOut} aria-disabled={busy}
        onClick={(event) => busy && event.preventDefault()}>
        {soldOut ? "Sold out" : busy ? "Adding…" : "Add to basket"}
      </button>
      <div role="status">
        {answer &&
          (answer.problems ? (
            <p className="problem">{Object.values(answer.problems)[0]}</p>
          ) : (
            <p>
              {answer.message ?? "Added."} <Link to="/basket">See your basket</Link>
            </p>
          ))}
      </div>
    </fetcher.Form>
  );
}
