import { useEffect } from "react";
import { data, Form, Link, redirect, useRevalidator } from "react-router";
import { api, load, patience } from "../api.server";
import { FormProblem } from "../components/Field";
import { Picture } from "../components/Picture";
import { cedis } from "../money";
import { clock, day, describeOrder } from "../orders";
import { privateHeaders, privatePage } from "../private";
import { membersOnly, send } from "../visit.server";
import type { Route } from "./+types/order";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = ({ params }) => privatePage(`Order ${params.number}`);

const ASK_EVERY = 4_000;
const ASK_FOR = 120_000;

export async function loader({ request, params }: Route.LoaderArgs) {
  const { headers } = await membersOnly(request);
  const path = { number: params.number };
  // Paystack adds this when it sends someone back.
  const isBack = new URL(request.url).searchParams.has("reference");
  const order = await load(
    api.GET("/api/orders/{number}", { params: { path }, headers, ...patience() }),
  );
  // Reading the order may have settled it. The basket in the header was read at the same
  // moment and may still hold the items, so load the page once more.
  if (isBack && order.status !== "awaiting_payment") throw redirect(`/orders/${order.number}`);
  return { order, isBack };
}

export async function action({ request, params }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const path = { number: params.number };
  const answer = await send(
    request,
    api.POST("/api/orders/{number}/cancel", { params: { path }, headers, ...patience() }),
  );
  return answer.ok ? null : data({ problems: answer.problems }, { status: answer.status });
}

export default function Order({ loaderData, actionData }: Route.ComponentProps) {
  const { order, isBack } = loaderData;
  const { heading, words } = describeOrder(order);
  const isWaiting = order.status === "awaiting_payment";
  useNews(isWaiting && isBack);

  return (
    <div className="page">
      <div role="status">
        <h1>{heading}</h1>
        {words && <p className="lead">{words}</p>}
        {isWaiting && (
          <p className="lead">
            {isBack
              ? "Paystack has not told us about a payment yet. If you have just paid, this page changes by itself in a moment."
              : `We are holding these items for you until ${clock(order.hold_until)}, Ghana time.`}
          </p>
        )}
      </div>
      <FormProblem>{actionData?.problems.form}</FormProblem>
      {isWaiting && (
        <div className="form-end after">
          {order.pay_url && (
            <a className="button" href={order.pay_url}>
              Continue to payment
            </a>
          )}
          <Form method="post">
            <button className="plain-button" type="submit">
              Cancel this order
            </button>
          </Form>
        </div>
      )}

      <div className="basket">
        <ul className="lines">
          {order.lines.map((line) => (
            <li className="line" key={`${line.product} ${line.colour} ${line.size}`}>
              <Picture name={line.picture} alt="" sizes="(min-width: 760px) 120px, 88px" />
              <div className="line-words">
                <h2>
                  <Link to={`/products/${line.product}`}>{line.name}</Link>
                </h2>
                <p className="note">{[line.colour, line.size].filter(Boolean).join(", ")}</p>
                <p className="note">
                  {line.quantity} at <span className="price">{cedis(line.price)}</span>
                </p>
              </div>
              <p className="line-total price">{cedis(line.total)}</p>
            </li>
          ))}
        </ul>
        <section className="summary" aria-labelledby="summary">
          <h2 id="summary">Order {order.number}</h2>
          <p className="note">{day(order.placed_at)}</p>
          <ul className="bill">
            <li>
              Items <span className="price">{cedis(order.items)}</span>
            </li>
            <li>
              <span>
                Delivery<span className="note">{order.delivery}</span>
              </span>
              <span className="price">{cedis(order.delivery_price)}</span>
            </li>
          </ul>
          <p className="summary-total">
            Total <span className="price">{cedis(order.total)}</span>
          </p>
          <address>
            <strong>{order.address.full_name}</strong>
            <br />
            {order.address.street}, {order.address.area}
            <br />
            {order.address.town}, {order.address.region}
            <br />
            {order.address.phone}
          </address>
          <p>This is a test order. No money moves and nothing is sent.</p>
        </section>
      </div>
      <p className="after">
        <Link to="/account">All your orders</Link>
      </p>
    </div>
  );
}

/** Ask again every few seconds, for a while. */
function useNews(isWaiting: boolean) {
  const { revalidate } = useRevalidator();
  useEffect(() => {
    if (!isWaiting) return;
    const asking = setInterval(revalidate, ASK_EVERY);
    const stopping = setTimeout(() => clearInterval(asking), ASK_FOR);
    return () => {
      clearInterval(asking);
      clearTimeout(stopping);
    };
  }, [isWaiting, revalidate]);
}
