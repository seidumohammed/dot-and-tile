import { data, Form, Link } from "react-router";
import { api, load, patience } from "../api.server";
import { FormProblem } from "../components/Field";
import { cedis } from "../money";
import { day, STATE } from "../orders";
import { privateHeaders, privatePage } from "../private";
import { field, membersOnly, send, type Problems } from "../visit.server";
import type { Route } from "./+types/account";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Your account");

export async function loader({ request }: Route.LoaderArgs) {
  const { me, headers } = await membersOnly(request);
  const [addresses, orders] = await Promise.all([
    load(api.GET("/api/addresses", { headers, ...patience() })),
    load(api.GET("/api/orders", { headers, ...patience() })),
  ]);
  return { me, addresses, orders };
}

export async function action({ request }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const form = await request.formData();
  if (field(form, "intent") === "confirm") {
    const answer = await send(
      request,
      api.POST("/api/account/confirmation", { headers, ...patience() }),
    );
    if (answer.ok) return { sent: true };
    return data({ unsent: answer.problems.form }, { status: answer.status });
  }
  const options = {
    params: { path: { address_id: Number(field(form, "id")) || 0 } },
    headers,
    ...patience(),
  };
  const answer = await send(
    request,
    field(form, "intent") === "remove"
      ? api.DELETE("/api/addresses/{address_id}", options)
      : api.PUT("/api/addresses/{address_id}/usual", options),
  );
  return answer.ok ? null : data({ problems: answer.problems }, { status: answer.status });
}

export default function Account({ loaderData, actionData }: Route.ComponentProps) {
  const { me, addresses, orders } = loaderData;
  const result: { problems?: Problems; sent?: boolean; unsent?: string } = actionData ?? {};
  return (
    <div className="page">
      <div className="account-top">
        <div>
          <h1>Your account</h1>
          <p className="lead">{me.email}</p>
        </div>
        <div className="form-end">
          {me.role && (
            <Link className="button" to="/staff">
              Open the staff area
            </Link>
          )}
          <Form method="post" action="/sign-out">
            <button className="button button-quiet" type="submit">
              Sign out
            </button>
          </Form>
        </div>
      </div>

      {!me.confirmed && (
        <section className="confirm" aria-labelledby="confirm">
          <h2 id="confirm">Confirm your email</h2>
          {result.sent ? (
            <p role="status">A new link is on its way. It works for a day.</p>
          ) : (
            <>
              <p>Open the link we emailed you, so we know this address is yours.</p>
              <FormProblem>{result.unsent}</FormProblem>
              <Form method="post" preventScrollReset>
                <button className="plain-button" type="submit" name="intent" value="confirm">
                  Send a new link
                </button>
              </Form>
            </>
          )}
        </section>
      )}

      <section aria-labelledby="orders">
        <h2 id="orders">Orders</h2>
        {orders.length === 0 && <p className="after">You have not ordered anything yet.</p>}
        <ul className="orders">
          {orders.map((order) => (
            <li key={order.number}>
              <Link to={`/orders/${order.number}`}>{order.number}</Link>
              <span>{day(order.placed_at)}</span>
              <span>{STATE[order.status]}</span>
              <span className="price">{cedis(order.total)}</span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="addresses">
        <h2 id="addresses">Addresses</h2>
        <FormProblem>{result.problems?.form}</FormProblem>
        {addresses.length === 0 && <p className="after">You have not saved an address yet.</p>}
        <ul className="addresses">
          {addresses.map((address) => (
            <li key={address.id}>
              {address.is_usual && <p className="tag">Usual address</p>}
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
                {address.phone}
              </address>
              <div className="line-tools">
                <Link to={`/account/addresses/${address.id}`}>
                  Change<span className="unseen"> the address in {address.street}</span>
                </Link>
                {!address.is_usual && (
                  <AddressButton id={address.id} intent="usual" street={address.street}>
                    Make usual
                  </AddressButton>
                )}
                <AddressButton id={address.id} intent="remove" street={address.street}>
                  Remove
                </AddressButton>
              </div>
            </li>
          ))}
        </ul>
        <p className="after">
          <Link className="button" to="/account/addresses/new">
            Add an address
          </Link>
        </p>
      </section>

      <section aria-labelledby="more">
        <h2 id="more">More</h2>
        <ul className="after plain-links">
          <li>
            <Link to="/wish-list">Your wish list</Link>
          </li>
          <li>
            <Link to="/basket">Your basket</Link>
          </li>
          <li>
            <Link to="/account/password">Change your password</Link>
          </li>
          <li>
            <Link to="/account/delete">Delete your account</Link>
          </li>
        </ul>
      </section>
    </div>
  );
}

type ButtonProps = { id: number; intent: string; street: string; children: string };

function AddressButton({ id, intent, street, children }: ButtonProps) {
  return (
    <Form method="post" preventScrollReset>
      <input type="hidden" name="id" value={id} />
      <button className="plain-button" type="submit" name="intent" value={intent}>
        {children}
        <span className="unseen"> the address in {street}</span>
      </button>
    </Form>
  );
}
