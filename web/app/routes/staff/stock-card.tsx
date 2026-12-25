import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../../api.server";
import { Field, FormProblem, useFirstProblem } from "../../components/Field";
import { clock, day } from "../../orders";
import { privatePage } from "../../private";
import { staffLoad, staffSend } from "../../staff.server";
import { field, type Problems } from "../../visit.server";
import type { Route } from "./+types/stock-card";

export const meta: Route.MetaFunction = ({ params }) => privatePage(`${params.sku}, staff area`);

export const loader = ({ request, params }: Route.LoaderArgs) =>
  staffLoad(request, (headers) =>
    api.GET("/api/staff/stock/{sku}", {
      params: { path: { sku: params.sku } },
      headers,
      ...patience(),
    }),
  );

const ACTIONS = [
  { value: "received", name: "Received", words: "New pieces arrived. They are added." },
  { value: "damaged", name: "Damaged", words: "Pieces that cannot be sold. They are taken out." },
  { value: "counted", name: "Counted", words: "You counted the shelf. This becomes the number." },
] as const;
type Action = (typeof ACTIONS)[number]["value"];

/** Whole numbers only. Anything else becomes a number that the API refuses. */
const whole = (typed: string) => (/^\d{1,6}$/.test(typed.trim()) ? Number(typed) : -1);

export async function action({ request, params }: Route.ActionArgs) {
  const form = await request.formData();
  const typed = {
    action: field(form, "action") as Action,
    amount: field(form, "amount"),
    note: field(form, "note"),
  };
  const answer = await staffSend(request, (headers) =>
    api.POST("/api/staff/stock/{sku}", {
      params: { path: { sku: params.sku } },
      body: { ...typed, amount: whole(typed.amount), seen: whole(field(form, "seen")) },
      headers,
      ...patience(),
    }),
  );
  const result: { done?: string; problems?: Problems; typed?: typeof typed } = answer.ok
    ? { done: "Saved." }
    : { problems: answer.problems, typed };
  return data(result, { status: answer.ok ? 200 : answer.status });
}

const REASON: Record<string, string> = {
  received: "Received",
  sold: "Sold",
  returned: "Returned",
  damaged: "Damaged",
  corrected: "Counted",
};

export default function StockCard({ loaderData: item, actionData, matches }: Route.ComponentProps) {
  const role = matches[0].loaderData.me.role;
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const typed = actionData?.typed;
  const form = useFirstProblem(problems);
  return (
    <div className="page">
      <p className="crumb">
        <Link to="/staff/stock">Stock</Link>
      </p>
      <h1>
        {item.name}, {[item.size, item.colour].filter(Boolean).join(", ")}
      </h1>
      <p className="lead">
        {item.on_hand} in stock
        {item.held > 0 && `, ${item.held} of them held for people who are paying now`}. Code{" "}
        {item.sku}.
      </p>
      <p className="done" role="status">
        {actionData?.done}
      </p>
      <div className="work">
        <section aria-labelledby="history">
          <h2 id="history">History</h2>
          {item.history.length === 0 && <p className="after">Nothing has come in yet.</p>}
          <ul className="rows">
            {item.history.map((line, i) => (
              <li key={item.history.length - i}>
                <div>
                  {REASON[line.reason]}
                  {line.note && <span className="note">: {line.note}</span>}
                  <p className="note">
                    {day(line.at)}, {clock(line.at)}
                  </p>
                </div>
                <span className="number">{line.change > 0 ? `+${line.change}` : line.change}</span>
              </li>
            ))}
          </ul>
        </section>
        {role !== "editor" ? (
          <section aria-labelledby="change">
            <h2 id="change">Change the stock</h2>
            {/* A saved change starts the form again. */}
            <Form
              method="post"
              className="form"
              ref={form}
              key={item.on_hand}
              noValidate
              preventScrollReset
            >
              <FormProblem>{problems?.form}</FormProblem>
              <input type="hidden" name="seen" value={item.on_hand} />
              <fieldset className="picks">
                <legend className="unseen">What happened?</legend>
                {ACTIONS.map(({ value, name, words }) => (
                  <label className="pick" key={value}>
                    <input
                      type="radio"
                      name="action"
                      value={value}
                      defaultChecked={value === (typed?.action || "received")}
                    />
                    <span>
                      <strong>{name}</strong>
                      <span className="note">{words}</span>
                    </span>
                  </label>
                ))}
              </fieldset>
              <Field
                name="amount"
                label="How many?"
                inputMode="numeric"
                autoComplete="off"
                defaultValue={typed?.amount}
                problem={problems?.amount}
                required
              />
              <Field
                name="note"
                label="Note (optional)"
                hint="Such as the supplier or what broke. No customer names."
                autoComplete="off"
                defaultValue={typed?.note}
                problem={problems?.note}
              />
              <button className="button" type="submit" disabled={busy}>
                Save the change
              </button>
            </Form>
          </section>
        ) : (
          <p className="note">
            Packers and owners change the stock. You can{" "}
            <Link to={`/staff/products/${item.product}`}>edit this product</Link>.
          </p>
        )}
      </div>
    </div>
  );
}
