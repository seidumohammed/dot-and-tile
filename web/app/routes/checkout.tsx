import { data, Form, Link, redirect, useNavigation, useSubmit } from "react-router";
import { api, load, patience } from "../api.server";
import { FormProblem } from "../components/Field";
import { cedis } from "../money";
import { privateHeaders, privatePage } from "../private";
import { field, type Keys, membersOnly, send } from "../visit.server";
import type { Route } from "./+types/checkout";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Check out");

const quote = (headers: Keys, address: string | null, delivery: string | null) =>
  load(
    api.GET("/api/checkout", {
      params: { query: { address_id: Number(address) || undefined, delivery: delivery || undefined } },
      headers,
      ...patience(),
    }),
  );

export async function loader({ request }: Route.LoaderArgs) {
  const { headers } = await membersOnly(request);
  const { searchParams } = new URL(request.url);
  return { page: await quote(headers, searchParams.get("address"), searchParams.get("delivery")) };
}

export async function action({ request }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const form = await request.formData();
  const address = field(form, "address");
  const delivery = field(form, "delivery");
  const answer = await send(
    request,
    api.POST("/api/orders", {
      body: { address_id: Number(address) || 0, delivery, total: Number(field(form, "total")) || 0 },
      headers,
      // Paystack may be slow, and giving up here would leave an order nobody can see.
      ...patience(25_000),
    }),
  );
  if (answer.ok) return redirect(answer.body.pay_url);
  // Show today's prices for what was chosen, so the next try can work.
  const page = await quote(headers, address, delivery);
  return data({ problems: answer.problems, page }, { status: answer.status });
}

export default function Checkout({ loaderData, actionData }: Route.ComponentProps) {
  const page = actionData?.page ?? loaderData.page;
  const { basket } = page;
  const submit = useSubmit();
  const navigation = useNavigation();
  const busy = navigation.state !== "idle";
  const paying = navigation.formMethod === "POST";

  const stop = whatIsMissing(page);
  if (stop) {
    return (
      <div className="page narrow">
        <h1>Check out</h1>
        <p className="lead">{stop.words}</p>
        <p className="after">
          <Link className="button" to={stop.to}>
            {stop.label}
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="page">
      <h1>Check out</h1>
      <FormProblem>{Object.values(actionData?.problems ?? {})[0]}</FormProblem>
      <Form
        method="post"
        className="basket"
        onChange={(event) =>
          submit(event.currentTarget, { method: "get", replace: true, preventScrollReset: true })
        }
      >
        <div className="steps">
          <fieldset className="picks">
            <legend>Where to?</legend>
            {page.addresses.map((address) => (
              <label className="pick" key={address.id}>
                <input
                  type="radio"
                  name="address"
                  value={address.id}
                  defaultChecked={address.id === page.address_id}
                />
                <span>
                  <strong>{address.full_name}</strong>
                  <span className="note">
                    {address.street}, {address.area}, {address.town}, {address.region}
                  </span>
                  <span className="note">{address.phone}</span>
                </span>
              </label>
            ))}
            <Link to="/account/addresses/new?next=%2Fcheckout">Add another address</Link>
          </fieldset>

          {/* Another region has other ways to deliver, so start this group again. */}
          <fieldset className="picks" key={page.address_id}>
            <legend>How fast?</legend>
            {page.ways.map((way) => (
              <label className="pick" key={way.slug}>
                <input
                  type="radio"
                  name="delivery"
                  value={way.slug}
                  defaultChecked={way.slug === page.delivery}
                />
                <span>{way.name}</span>
                <span className="price">{cedis(way.price)}</span>
              </label>
            ))}
          </fieldset>
          <noscript>
            <button className="button button-quiet" type="submit" formMethod="get">
              Update the total
            </button>
          </noscript>
        </div>

        <section className="summary" aria-labelledby="summary">
          <h2 id="summary">Your order</h2>
          <ul className="bill">
            {basket.lines.map((line) => (
              <li key={line.sku}>
                <span>
                  {line.quantity} × {line.name}
                  <span className="note">
                    {[line.colour?.name, line.size].filter(Boolean).join(", ")}
                  </span>
                </span>
                <span className="price">{cedis(line.total)}</span>
              </li>
            ))}
            <li>
              Delivery <span className="price">{cedis(page.delivery_price)}</span>
            </li>
          </ul>
          <p className="summary-total" role="status">
            Total <span className="price">{cedis(page.total)}</span>
          </p>
          <input type="hidden" name="total" value={page.total} />
          <button className="button" type="submit" disabled={busy}>
            {paying ? "Opening Paystack" : `Pay ${cedis(page.total)}`}
          </button>
          <p>
            <strong>This is a test payment.</strong> No money moves and nothing is sent. Use one
            of Paystack's test cards on the next page, not your own.
          </p>
          <p className="note">We hold these items for 15 minutes while you pay.</p>
          <p>
            <Link to="/basket">Change your basket</Link>
          </p>
        </section>
      </Form>
    </div>
  );
}

/** What has to be done before anyone can pay, and where. */
function whatIsMissing(page: Route.ComponentProps["loaderData"]["page"]) {
  if (page.basket.lines.length === 0)
    return { words: "Your basket is empty.", to: "/shop", label: "See everything we make" };
  if (!page.open)
    return {
      words: "The checkout is not open yet. Your basket is saved.",
      to: "/basket",
      label: "Back to your basket",
    };
  if (!page.basket.ready)
    return {
      words: "Something in your basket has changed. Look at it before you pay.",
      to: "/basket",
      label: "Look at your basket",
    };
  if (!page.confirmed)
    return {
      words: "Confirm your email first, so we can reach you about your order.",
      to: "/account",
      label: "Go to your account",
    };
  if (page.addresses.length === 0)
    return {
      words: "Tell us where to deliver.",
      to: "/account/addresses/new?next=%2Fcheckout",
      label: "Add an address",
    };
}
