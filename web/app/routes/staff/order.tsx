import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../../api.server";
import { FormProblem } from "../../components/Field";
import { Picture } from "../../components/Picture";
import { cedis } from "../../money";
import { clock, day } from "../../orders";
import { privatePage } from "../../private";
import type { components } from "../../schema";
import { SHELVES, STAFF_STATE } from "../../staff";
import { staffLoad, staffSend } from "../../staff.server";
import { field } from "../../visit.server";
import type { Route } from "./+types/order";

type State = components["schemas"]["OrderStatus"];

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
  const answer = await staffSend(request, (headers) =>
    api.POST("/api/staff/orders/{number}/move", {
      params: { path: { number: params.number } },
      // The API checks that these are states.
      body: { seen: field(form, "seen") as State, to: field(form, "to") as State },
      headers,
      ...patience(),
    }),
  );
  return answer.ok ? null : data({ problems: answer.problems }, { status: answer.status });
}

const FORWARD: Partial<Record<State, string>> = {
  packed: "Mark as packed",
  sent: "Mark as sent",
  delivered: "Mark as delivered",
};

export default function StaffOrder({ loaderData: order, actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const shelf = SHELVES.find((one) => one === order.status) ?? "paid";
  const { address, back, forward } = order;
  return (
    <div className="page">
      <p className="crumb">
        <Link to={`/staff/orders?status=${shelf}`}>Orders: {STAFF_STATE[shelf].toLowerCase()}</Link>
      </p>
      <h1>{order.number}</h1>
      <p className="lead">
        {STAFF_STATE[shelf]}. Placed on {day(order.placed_at)} at {clock(order.placed_at)}.
      </p>
      <div className="basket">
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
                ? "This shopper deleted their account, and the address with it. The order cannot be sent."
                : "The order has arrived, so the address is hidden. An owner can still see it."}
            </p>
          )}
          <p>
            {order.delivery}
            <br />
            Paid <span className="price">{cedis(order.total)}</span>
          </p>
          <FormProblem>{actionData?.problems.form}</FormProblem>
          <Form method="post" className="moves" preventScrollReset>
            <input type="hidden" name="seen" value={order.status} />
            {forward && (
              <button className="button" type="submit" name="to" value={forward} disabled={busy}>
                {FORWARD[forward]}
              </button>
            )}
            {back && (
              <button className="plain-button" type="submit" name="to" value={back} disabled={busy}>
                Move back to “{STAFF_STATE[back as keyof typeof STAFF_STATE].toLowerCase()}”
              </button>
            )}
          </Form>
        </section>
      </div>
    </div>
  );
}
