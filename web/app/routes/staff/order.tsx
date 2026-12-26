import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../../api.server";
import { Field, FormProblem, TextArea } from "../../components/Field";
import { Picture } from "../../components/Picture";
import { Timeline } from "../../components/Timeline";
import { cedis, toPesewas } from "../../money";
import { clock, day, REFUND_STATE, RETURN_REASON } from "../../orders";
import { privatePage } from "../../private";
import type { components } from "../../schema";
import { ANY_STATE, problemsFor, type Result, SHELVES, STAFF_STATE } from "../../staff";
import { staffLoad, staffSend } from "../../staff.server";
import { field } from "../../visit.server";
import type { Route } from "./+types/order";

type State = components["schemas"]["OrderStatus"];
type Order = components["schemas"]["StaffOrder"];

export const meta: Route.MetaFunction = ({ params }) =>
  privatePage(`Order ${params.number}, staff area`);

export const loader = ({ request, params }: Route.LoaderArgs) =>
  staffLoad(request, (headers) =>
    api.GET("/api/staff/orders/{number}", {
      params: { path: { number: params.number } },
      headers,
      ...patience(),
    }),
  );

export async function action({ request, params }: Route.ActionArgs) {
  const form = await request.formData();
  const intent = field(form, "intent");
  const id = Number(field(form, "id"));
  const of = intent === "answer" || intent === "arrived" ? `return-${id}` : intent;
  const path = { number: params.number };
  const back = { ...path, return_id: id };
  const amount = toPesewas(field(form, "amount"));
  if (intent === "refund" && !amount) {
    const problems = { amount: "Enter an amount, such as 15 or 15.50." };
    return data<Result>({ of, problems }, { status: 422 });
  }
  const answer = await staffSend(request, (headers) => {
    const shared = { headers, ...patience() };
    switch (intent) {
      case "cancel":
        return api.POST("/api/staff/orders/{number}/cancel", {
          params: { path },
          body: { reason: field(form, "reason") },
          ...shared,
        });
      case "refund":
        return api.POST("/api/staff/orders/{number}/refunds", {
          params: { path },
          body: { amount: amount!, reason: field(form, "reason"), seen: Number(field(form, "seen")) },
          ...shared,
        });
      case "again":
        return api.POST("/api/staff/orders/{number}/refunds/{refund_id}/again", {
          params: { path: { ...path, refund_id: id } },
          ...shared,
        });
      case "answer":
        return api.POST("/api/staff/orders/{number}/returns/{return_id}/answer", {
          params: { path: back },
          body: { agree: field(form, "agree") === "yes", answer: field(form, "answer") },
          ...shared,
        });
      case "arrived":
        return api.POST("/api/staff/orders/{number}/returns/{return_id}/arrived", {
          params: { path: back },
          body: {
            lines: form.getAll("line").map((line) => ({
              line: Number(line),
              good: Number(field(form, `good-${line}`)),
              damaged: Number(field(form, `damaged-${line}`)),
            })),
          },
          ...shared,
        });
      default:
        return api.POST("/api/staff/orders/{number}/move", {
          params: { path },
          // The API checks that these are states.
          body: {
            seen: field(form, "seen") as State,
            to: field(form, "to") as State,
            courier: field(form, "courier"),
            tracking: field(form, "tracking"),
          },
          ...shared,
        });
    }
  });
  if (answer.ok) return null;
  return data<Result>({ of, problems: answer.problems }, { status: answer.status });
}

const FORWARD: Partial<Record<State, string>> = {
  packed: "Mark as packed",
  sent: "Mark as sent",
  delivered: "Mark as delivered",
};

export default function StaffOrder({ loaderData: order, actionData, matches }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const isOwner = matches[0].loaderData.me.role === "owner";
  const shelf = SHELVES.find((one) => one === order.status);
  const { address, back, forward } = order;
  const moving = problemsFor(actionData, "move");
  return (
    <div className="page">
      <p className="crumb">
        <Link to={`/staff/orders?status=${shelf ?? "paid"}`}>
          Orders: {STAFF_STATE[shelf ?? "paid"].toLowerCase()}
        </Link>
      </p>
      <h1>{order.number}</h1>
      <p className="lead">
        {ANY_STATE[order.status]}. Placed on {day(order.placed_at)} at {clock(order.placed_at)}.
      </p>
      {shelf && <Timeline steps={order.steps} />}
      <div className="basket">
        <div>
          <ul>
            {order.lines.map((line) => (
              <li className="line" key={line.sku}>
                <Picture name={line.picture} alt="" sizes="7.5rem" />
                <div>
                  <h2>{line.name}</h2>
                  <p>
                    {line.size}
                    {line.colour && `, ${line.colour}`}
                  </p>
                  <p className="note">{line.sku}</p>
                </div>
                <p className="line-total">
                  <span className="unseen">Pack </span>
                  {line.quantity === 1 ? "1 piece" : `${line.quantity} pieces`}
                </p>
              </li>
            ))}
          </ul>
          {order.returns.map((one) => (
            <Return key={one.id} order={order} one={one} actionData={actionData} busy={busy} />
          ))}
          <Money order={order} isOwner={isOwner} actionData={actionData} busy={busy} />
        </div>
        <section className="summary" aria-labelledby="send-to">
          <h2 id="send-to">Send to</h2>
          {address ? (
            <address>
              <strong>{address.full_name}</strong>
              <br />
              {address.street}
              <br />
              {address.area}, {address.town}
              <br />
              {address.region}
              {address.digital_address && (
                <>
                  <br />
                  {address.digital_address}
                </>
              )}
              <br />
              <a href={`tel:${address.phone}`}>{address.phone}</a>
            </address>
          ) : (
            <p>
              {order.no_address === "account_deleted"
                ? "This shopper deleted their account, and the address with it."
                : "Nothing more has to go there, so the address is hidden. An owner can still see it."}
            </p>
          )}
          <p>
            {order.delivery}
            <br />
            Paid <span className="price">{cedis(order.total)}</span>
          </p>
          {(order.courier || order.tracking) && (
            <p>
              {order.courier}
              <br />
              {order.tracking}
            </p>
          )}
          <FormProblem>{moving.form ?? moving.courier ?? moving.tracking}</FormProblem>
          {(forward || back) && (
            <Form method="post" className="moves" preventScrollReset>
              <input type="hidden" name="intent" value="move" />
              <input type="hidden" name="seen" value={order.status} />
              {forward === "sent" && (
                <>
                  <Field name="courier" label="Carried by (optional)" maxLength={60} />
                  <Field name="tracking" label="Tracking number (optional)" maxLength={60} />
                </>
              )}
              {forward && (
                <button className="button" type="submit" name="to" value={forward} disabled={busy}>
                  {FORWARD[forward]}
                </button>
              )}
              {back && (
                <button className="plain-button" type="submit" name="to" value={back} disabled={busy}>
                  Move back to “{ANY_STATE[back].toLowerCase()}”
                </button>
              )}
            </Form>
          )}
        </section>
      </div>
    </div>
  );
}

type Shared = { order: Order; actionData: Result | null | undefined; busy: boolean };

const ANSWERED = {
  asked: "Waiting for an answer",
  agreed: "Agreed, waiting for the items",
  refused: "Refused",
  withdrawn: "Withdrawn",
  received: "Arrived",
};

function Return({ order, one, actionData, busy }: Shared & { one: Order["returns"][number] }) {
  const of = `return-${one.id}`;
  const problems = problemsFor(actionData, of);
  const lines = new Map(order.lines.map((line) => [line.id, line]));
  return (
    <section className="aftercare" aria-labelledby={of}>
      <h2 id={of}>Return: {ANSWERED[one.status].toLowerCase()}</h2>
      <p>
        {RETURN_REASON[one.reason]}. Asked on {day(one.at)}.
      </p>
      {one.note && <p>“{one.note}”</p>}
      <ul>
        {one.lines.map((line) => (
          <li key={line.line}>
            {line.quantity} x {lines.get(line.line)?.name} ({lines.get(line.line)?.sku})
            {one.status === "received" && `: ${line.good} to sell again, ${line.damaged} damaged`}
          </li>
        ))}
      </ul>
      {one.answer && <p className="note">Our answer: {one.answer}</p>}
      <FormProblem>{problems.form}</FormProblem>
      {one.status === "agreed" && (
        <Form method="post" className="form" preventScrollReset>
          <input type="hidden" name="intent" value="arrived" />
          <input type="hidden" name="id" value={one.id} />
          {one.lines.map((line) => (
            <fieldset className="counts" key={line.line}>
              <legend>{lines.get(line.line)?.sku}: how many arrived?</legend>
              <input type="hidden" name="line" value={line.line} />
              <Field
                id={`good-${one.id}-${line.line}`}
                name={`good-${line.line}`}
                label="Fit to sell"
                type="number"
                min={0}
                max={line.quantity}
                defaultValue={line.quantity}
              />
              <Field
                id={`damaged-${one.id}-${line.line}`}
                name={`damaged-${line.line}`}
                label="Damaged"
                type="number"
                min={0}
                max={line.quantity}
                defaultValue={0}
              />
            </fieldset>
          ))}
          <div className="form-end">
            <button className="button" type="submit" disabled={busy}>
              Put in stock and refund
            </button>
          </div>
        </Form>
      )}
      {(one.status === "asked" || one.status === "agreed") && (
        <details className="fold" open={one.status === "asked" ? true : undefined}>
          <summary>{one.status === "asked" ? "Answer" : "Refuse after all"}</summary>
          <Form method="post" className="form" preventScrollReset noValidate>
            <input type="hidden" name="intent" value="answer" />
            <input type="hidden" name="id" value={one.id} />
            <TextArea
              id={`answer-${one.id}`}
              name="answer"
              label="Words for the shopper"
              hint="They are emailed and shown on the order."
              problem={problems.answer}
            />
            <div className="form-end">
              {one.status === "asked" && (
                <button className="button" type="submit" name="agree" value="yes" disabled={busy}>
                  Agree to the return
                </button>
              )}
              <button className="plain-button" type="submit" name="agree" value="no" disabled={busy}>
                Refuse
              </button>
            </div>
          </Form>
        </details>
      )}
    </section>
  );
}

function Money({ order, isOwner, actionData, busy }: Shared & { isOwner: boolean }) {
  const cancel = problemsFor(actionData, "cancel");
  const refund = problemsFor(actionData, "refund");
  const again = problemsFor(actionData, "again");
  if (order.refunds.length === 0 && !isOwner) return null;
  return (
    <section className="aftercare" aria-labelledby="money">
      <h2 id="money">Money</h2>
      <p>
        Paid {cedis(order.total)}. Not refunded: {cedis(order.left)}.
      </p>
      <FormProblem>{again.form}</FormProblem>
      <ul>
        {order.refunds.map((one) => (
          <li key={one.id}>
            <p>
              <strong className="price">{cedis(one.amount)}</strong> {REFUND_STATE[one.status]}
            </p>
            <p className="note">
              {one.reason}
              <br />
              {day(one.at)}
            </p>
            {isOwner && one.status === "failed" && (
              <Form method="post" preventScrollReset>
                <input type="hidden" name="intent" value="again" />
                <input type="hidden" name="id" value={one.id} />
                <button className="plain-button" type="submit" disabled={busy}>
                  Try this refund again
                </button>
              </Form>
            )}
          </li>
        ))}
      </ul>
      {isOwner && order.left > 0 && (
        <details className="fold" open={refund.form || refund.amount || refund.reason ? true : undefined}>
          <summary>Refund a part</summary>
          <p className="note">For a late parcel or a small fault, when nothing comes back.</p>
          <Form method="post" className="form" preventScrollReset noValidate>
            <FormProblem>{refund.form}</FormProblem>
            <input type="hidden" name="intent" value="refund" />
            <input type="hidden" name="seen" value={order.left} />
            <Field name="amount" label="Amount in GH₵" inputMode="decimal" problem={refund.amount} />
            <Field
              id="refund-reason"
              name="reason"
              label="Why"
              hint="The shopper reads this."
              maxLength={200}
              problem={refund.reason}
            />
            <div className="form-end">
              <button className="button" type="submit" disabled={busy}>
                Refund this amount
              </button>
            </div>
          </Form>
        </details>
      )}
      {isOwner && order.can_cancel && (
        <details className="fold" open={cancel.form || cancel.reason ? true : undefined}>
          <summary>Cancel this order</summary>
          <p className="note">The items go back into stock and {cedis(order.left)} is refunded.</p>
          <Form method="post" className="form" preventScrollReset noValidate>
            <FormProblem>{cancel.form}</FormProblem>
            <input type="hidden" name="intent" value="cancel" />
            <Field
              id="cancel-reason"
              name="reason"
              label="Why"
              hint="The shopper reads this."
              maxLength={200}
              problem={cancel.reason}
            />
            <div className="form-end">
              <button className="button button-danger" type="submit" disabled={busy}>
                Cancel and refund
              </button>
            </div>
          </Form>
        </details>
      )}
    </section>
  );
}
