import { useEffect, useRef } from "react";
import { data, Link, redirect, useFetcher, useRouteLoaderData } from "react-router";
import { api, load, patience } from "../api.server";
import { FormProblem } from "../components/Field";
import { Picture } from "../components/Picture";
import { cedis } from "../money";
import { signInAddress } from "../next";
import { privateHeaders, privatePage } from "../private";
import type { loader as rootLoader } from "../root";
import type { components } from "../schema";
import { field, keepBasket, keysFrom, send } from "../visit.server";
import type { Route } from "./+types/basket";

type Line = components["schemas"]["BasketLineOut"];

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Your basket");

export async function loader({ request }: Route.LoaderArgs) {
  const headers = await keysFrom(request);
  return { basket: await load(api.GET("/api/basket", { headers, ...patience() })) };
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const headers = await keysFrom(request);
  const intent = field(form, "intent");
  const sku = field(form, "sku");
  const quantity = Number(field(form, "quantity")) || 1;
  const refuse = (problems: Record<string, string>, status: number) =>
    data({ sku, message: null, problems }, { status });

  if (!sku) return refuse({ sku: "Choose a size first." }, 400);
  const path = { sku };

  if (intent === "remove") {
    const gone = await send(
      request,
      api.DELETE("/api/basket/lines/{sku}", { params: { path }, headers, ...patience() }),
    );
    if (!gone.ok) return refuse(gone.problems, gone.status);
    return { sku, message: null, problems: undefined };
  }

  const changed = await send(
    request,
    intent === "set"
      ? api.PUT("/api/basket/lines/{sku}", {
          params: { path },
          body: { quantity },
          headers,
          ...patience(),
        })
      : api.POST("/api/basket/lines", { body: { sku, quantity }, headers, ...patience() }),
  );
  if (!changed.ok) return refuse(changed.problems, changed.status);

  // Save a new guest's key, and give a returning guest another 60 days.
  const key = changed.body.new_key ?? (headers["X-Session"] ? undefined : headers["X-Basket"]);
  const cookie = key ? { headers: { "Set-Cookie": await keepBasket(key) } } : undefined;
  if (intent === "add" && !form.has("stay")) throw redirect("/basket", cookie);
  return data({ sku, message: changed.body.message, problems: undefined }, cookie);
}

export default function Basket({ loaderData: { basket }, actionData }: Route.ComponentProps) {
  const me = useRouteLoaderData<typeof rootLoader>("root")?.me;
  const count = basket.lines.reduce((sum, line) => sum + line.quantity, 0);

  // The Remove button disappears with its line, so give the keyboard somewhere to be.
  const heading = useRef<HTMLHeadingElement>(null);
  const before = useRef(basket.lines.length);
  useEffect(() => {
    if (basket.lines.length < before.current) heading.current?.focus();
    before.current = basket.lines.length;
  }, [basket.lines.length]);

  return (
    <div className="page">
      <h1 ref={heading} tabIndex={-1}>
        Your basket
      </h1>
      <p className="lead" role="status">
        {count === 0 ? "It is empty." : `${count} ${count === 1 ? "item" : "items"}`}
      </p>
      {actionData?.problems && (
        <FormProblem>{Object.values(actionData.problems)[0]}</FormProblem>
      )}

      {count === 0 ? (
        <div className="after">
          <Link className="button" to="/shop">
            See everything we make
          </Link>
        </div>
      ) : (
        <div className="basket">
          <ul className="lines">
            {basket.lines.map((line) => (
              <BasketLine key={line.sku} line={line} />
            ))}
          </ul>
          <section className="summary" aria-labelledby="summary">
            <h2 id="summary">Summary</h2>
            <p className="summary-total">
              Items <span className="price">{cedis(basket.subtotal)}</span>
            </p>
            <p className="note">Prices include tax. Delivery is added at checkout.</p>
            {!basket.ready && (
              <p className="problem">Some items need your attention before you can buy.</p>
            )}
            {basket.ready && basket.can_check_out && (
              <Link className="button" to="/checkout">
                Check out
              </Link>
            )}
            <p>
              {!basket.can_check_out && "Checkout is not open yet. "}Items in a basket are not
              held, so they can still sell out.
            </p>
            {me && !me.email && (
              <p>
                <Link to={signInAddress("/basket")}>Sign in</Link> to see this basket on your
                other devices.
              </p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function BasketLine({ line }: { line: Line }) {
  const fetcher = useFetcher<typeof action>();
  const gone = line.problem === "gone" || line.problem === "sold_out";
  const choice = [line.colour?.name, line.size].filter(Boolean).join(", ");
  const query = new URLSearchParams({ size: line.size });
  if (line.colour) query.set("colour", line.colour.slug);
  const id = `quantity-${line.sku}`;

  // Keep the number that was asked for, even when there are not that many now.
  const numbers = Array.from({ length: line.most }, (_, i) => i + 1);
  if (line.quantity > line.most) numbers.push(line.quantity);
  const problem = fetcher.data?.problems && Object.values(fetcher.data.problems)[0];

  return (
    <li className={fetcher.state === "idle" ? "line" : "line is-waiting"}>
      <Picture name={line.picture} alt="" sizes="(min-width: 760px) 120px, 88px" />
      <div className="line-words">
        <h2>
          {line.problem === "gone" ? (
            line.name
          ) : (
            <Link to={`/products/${line.product}?${query}`}>{line.name}</Link>
          )}
        </h2>
        <p className="note">
          {choice}, <span className="price">{cedis(line.price)}</span> each
        </p>
        {line.old_price !== null && !gone && (
          <p className="tag">
            The price was <span className="price">{cedis(line.old_price)}</span> when you added
            this
          </p>
        )}
        {line.problem === "gone" && <p className="problem">We do not sell this any more.</p>}
        {line.problem === "sold_out" && <p className="problem">This has sold out.</p>}
        {line.problem === "fewer" && (
          <p className="problem">Only {line.left} left. Choose a smaller number.</p>
        )}
        {problem && <FormProblem>{problem}</FormProblem>}
        <div className="line-tools">
          {!gone && (
            <fetcher.Form method="post" action="/basket">
              <input type="hidden" name="intent" value="set" />
              <input type="hidden" name="sku" value={line.sku} />
              <label htmlFor={id}>
                Quantity<span className="unseen"> of {line.name}, {choice}</span>
              </label>
              <select
                id={id}
                name="quantity"
                key={line.quantity}
                defaultValue={line.quantity}
                onChange={(event) => fetcher.submit(event.currentTarget.form)}
              >
                {numbers.map((number) => (
                  <option key={number}>{number}</option>
                ))}
              </select>
              <noscript>
                <button type="submit">Update</button>
              </noscript>
            </fetcher.Form>
          )}
          <fetcher.Form method="post" action="/basket">
            <input type="hidden" name="intent" value="remove" />
            <input type="hidden" name="sku" value={line.sku} />
            <button className="plain-button" type="submit">
              Remove<span className="unseen"> {line.name}, {choice}</span>
            </button>
          </fetcher.Form>
        </div>
      </div>
      <p className="line-total price">{gone ? "" : cedis(line.total)}</p>
    </li>
  );
}
