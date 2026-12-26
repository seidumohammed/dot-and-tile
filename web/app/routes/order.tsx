import { useEffect } from "react";
import { data, Form, Link, redirect, useNavigation, useRevalidator } from "react-router";
import { api, load, patience } from "../api.server";
import { FormProblem, TextArea } from "../components/Field";
import { Picture } from "../components/Picture";
import { Timeline } from "../components/Timeline";
import { cedis } from "../money";
import { clock, day, describeOrder, REFUND_STATE, RETURN_REASON, RETURN_STATE } from "../orders";
import type { Order as OrderData } from "../orders";
import { privateHeaders, privatePage } from "../private";
import type { components } from "../schema";
import type { Result } from "../staff";
import { problemsFor } from "../staff";
import { field, membersOnly, send } from "../visit.server";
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

type Reason = components["schemas"]["ReturnReason"];

export async function action({ request, params }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const path = { number: params.number };
  const form = await request.formData();
  const intent = field(form, "intent");
  const shared = { headers, ...patience() };
  const answer = await send(
    request,
    intent === "return"
      ? api.POST("/api/orders/{number}/returns", {
          params: { path },
          body: {
            // The API checks that this is a reason.
            reason: field(form, "reason") as Reason,
            note: field(form, "note"),
            lines: [...form.keys()]
              .filter((name) => name.startsWith("line-") && Number(field(form, name)) > 0)
              .map((name) => ({ line: Number(name.slice(5)), quantity: Number(field(form, name)) })),
          },
          ...shared,
        })
      : intent === "withdraw"
        ? api.POST("/api/orders/{number}/returns/{return_id}/withdraw", {
            params: { path: { ...path, return_id: Number(field(form, "id")) } },
            ...shared,
          })
        : api.POST("/api/orders/{number}/cancel", { params: { path }, ...shared }),
  );
  if (answer.ok) return null;
  return data<Result>({ of: intent, problems: answer.problems }, { status: answer.status });
}

export default function Order({ loaderData, actionData }: Route.ComponentProps) {
  const { order, isBack } = loaderData;
  const { heading, words } = describeOrder(order);
  const isWaiting = order.status === "awaiting_payment";
  const onItsWay = !isWaiting && order.status !== "cancelled" && order.status !== "expired";
  const busy = useNavigation().formMethod === "POST";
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
      <FormProblem>
        {problemsFor(actionData, "cancel").form ?? problemsFor(actionData, "withdraw").form}
      </FormProblem>
      {isWaiting && (
        <div className="form-end after">
          {order.pay_url && (
            <a className="button" href={order.pay_url}>
              Continue to payment
            </a>
          )}
          <Form method="post">
            <button className="plain-button" type="submit" name="intent" value="cancel">
              Cancel this order
            </button>
          </Form>
        </div>
      )}
      {onItsWay && <Timeline steps={order.steps} />}
      {onItsWay && (order.courier || order.tracking) && (
        <p>
          {order.courier && <>Carried by {order.courier}. </>}
          {order.tracking && <>Tracking number: {order.tracking}</>}
        </p>
      )}

      <div className="basket">
        <div>
          <ul className="lines">
            {order.lines.map((line) => (
              <li className="line" key={line.id}>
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
          <Refunds order={order} />
          <Returns order={order} actionData={actionData} busy={busy} />
          {order.can_cancel && !isWaiting && (
            <details className="fold">
              <summary>Cancel this order</summary>
              <p>
                We have not packed it yet, so you can still cancel. You get{" "}
                {cedis(order.total)} back.
              </p>
              <Form method="post">
                <button className="button button-danger" type="submit" name="intent" value="cancel" disabled={busy}>
                  Cancel and refund me
                </button>
              </Form>
            </details>
          )}
        </div>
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
          {order.address.full_name && (
            <address>
              <strong>{order.address.full_name}</strong>
              <br />
              {order.address.street}, {order.address.area}
              <br />
              {order.address.town}, {order.address.region}
              <br />
              {order.address.phone}
            </address>
          )}
          <p>This is a test order. No money moves and nothing is sent.</p>
        </section>
      </div>
      <p className="after">
        <Link to="/account">All your orders</Link>
      </p>
    </div>
  );
}

function Refunds({ order }: { order: OrderData }) {
  if (order.refunds.length === 0) return null;
  return (
    <section className="aftercare" aria-labelledby="refunds">
      <h2 id="refunds">Refunds</h2>
      <ul>
        {order.refunds.map((refund) => (
          <li key={refund.id}>
            <p>
              <strong className="price">{cedis(refund.amount)}</strong> {REFUND_STATE[refund.status]}
            </p>
            <p className="note">
              {refund.reason}
              <br />
              {day(refund.at)}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

type ReturnsProps = { order: OrderData; actionData: Result | null | undefined; busy: boolean };

function Returns({ order, actionData, busy }: ReturnsProps) {
  const problems = problemsFor(actionData, "return");
  const names = new Map(order.lines.map((line) => [line.id, line]));
  const called = (id: number) => {
    const line = names.get(id);
    return line ? [line.name, line.colour, line.size].filter(Boolean).join(", ") : "";
  };
  if (order.returns.length === 0 && order.returnable.length === 0) return null;
  return (
    <section className="aftercare" aria-labelledby="returns">
      <h2 id="returns">Returns</h2>
      <ul>
        {order.returns.map((one) => (
          <li key={one.id}>
            <p>{RETURN_STATE[one.status]}</p>
            <p className="note">
              {one.lines.map((line) => `${line.quantity} x ${called(line.line)}`).join("; ")}.
              Asked on {day(one.at)}.
            </p>
            {one.answer && <p>From the shop: {one.answer}</p>}
            {(one.status === "asked" || one.status === "agreed") && (
              <Form method="post" preventScrollReset>
                <input type="hidden" name="id" value={one.id} />
                <button className="plain-button" type="submit" name="intent" value="withdraw" disabled={busy}>
                  Keep the items after all
                </button>
              </Form>
            )}
          </li>
        ))}
      </ul>
      {order.returnable.length > 0 && order.return_until && (
        <details className="fold" open={problems.form || problems.lines || problems.note ? true : undefined}>
          <summary>Return something</summary>
          <p className="note">
            You can ask until {day(order.return_until)}. We refund the price of each item that
            comes back.
          </p>
          <Form method="post" className="form" preventScrollReset noValidate>
            <FormProblem>{problems.form ?? problems.lines}</FormProblem>
            {order.returnable.map(({ line, most }) => (
              <div className="field" key={line}>
                <label htmlFor={`line-${line}`}>How many of {called(line)}?</label>
                <select id={`line-${line}`} name={`line-${line}`} defaultValue="0">
                  {Array.from({ length: most + 1 }, (_, count) => (
                    <option key={count} value={count}>
                      {count}
                    </option>
                  ))}
                </select>
              </div>
            ))}
            <fieldset className="choices">
              <legend>Why?</legend>
              {Object.entries(RETURN_REASON).map(([value, label]) => (
                <label key={value}>
                  <input type="radio" name="reason" value={value} defaultChecked={value === "damaged"} />
                  {label}
                </label>
              ))}
            </fieldset>
            <TextArea
              name="note"
              label="What is wrong?"
              hint="Needed unless you changed your mind."
              problem={problems.note}
            />
            <div className="form-end">
              <button className="button" type="submit" name="intent" value="return" disabled={busy}>
                Ask to return
              </button>
            </div>
          </Form>
        </details>
      )}
    </section>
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
