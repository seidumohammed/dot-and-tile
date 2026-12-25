import { data, Form, Link, redirect, useNavigation } from "react-router";
import { api, load, patience } from "../api.server";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { safeNext } from "../next";
import { privateHeaders, privatePage } from "../private";
import { field, membersOnly, send } from "../visit.server";
import type { Route } from "./+types/address";

const FIELDS = [
  "full_name",
  "phone",
  "street",
  "area",
  "town",
  "region",
  "digital_address",
] as const;

type Typed = Record<(typeof FIELDS)[number], string>;

export const headers = privateHeaders;
export const meta: Route.MetaFunction = ({ params }) =>
  privatePage(params.id === "new" ? "Add an address" : "Change an address");

export async function loader({ request, params }: Route.LoaderArgs) {
  const { headers } = await membersOnly(request);
  const [help, addresses] = await Promise.all([
    load(api.GET("/api/form-help", patience())),
    load(api.GET("/api/addresses", { headers, ...patience() })),
  ]);
  const saved = addresses.find(({ id }) => String(id) === params.id);
  if (!saved && params.id !== "new") throw data(null, { status: 404 });
  return { help, saved, next: nextOf(request) };
}

export async function action({ request, params }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const form = await request.formData();
  const body = Object.fromEntries(FIELDS.map((name) => [name, field(form, name)])) as Typed;
  const answer = await send(
    request,
    params.id === "new"
      ? api.POST("/api/addresses", { body, headers, ...patience() })
      : api.PUT("/api/addresses/{address_id}", {
          params: { path: { address_id: Number(params.id) || 0 } },
          body,
          headers,
          ...patience(),
        }),
  );
  if (answer.ok) return redirect(nextOf(request));
  return data({ problems: answer.problems, typed: body }, { status: answer.status });
}

/** The checkout sends people here, and wants them back. */
const nextOf = (request: Request) => safeNext(new URL(request.url).searchParams.get("next"));

export default function Address({ loaderData, actionData, params }: Route.ComponentProps) {
  const { help, saved, next } = loaderData;
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  const start: Partial<Typed> = actionData?.typed ?? saved ?? {};
  const shared = (name: keyof Typed) => ({
    name,
    defaultValue: start[name],
    problem: problems?.[name],
  });

  return (
    <div className="page narrow">
      <h1>{params.id === "new" ? "Add an address" : "Change this address"}</h1>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form}</FormProblem>
        <Field {...shared("full_name")} label="Full name" autoComplete="name" required />
        <Field
          {...shared("phone")}
          label="Mobile number"
          hint="The rider calls this number."
          type="tel"
          autoComplete="tel"
          required
        />
        <Field
          {...shared("street")}
          label="House number and street"
          autoComplete="address-line1"
          required
        />
        <Field
          {...shared("area")}
          label="Area or landmark"
          autoComplete="address-line2"
          required
        />
        <Field
          {...shared("town")}
          label="Town or city"
          autoComplete="address-level2"
          required
        />
        <div className="field">
          <label htmlFor="region">Region</label>
          <select
            id="region"
            name="region"
            defaultValue={start.region ?? ""}
            autoComplete="address-level1"
            aria-invalid={problems?.region ? true : undefined}
            aria-describedby={problems?.region ? "region-problem" : undefined}
            required
          >
            <option value="">Choose a region</option>
            {help.regions.map((region) => (
              <option key={region}>{region}</option>
            ))}
          </select>
          {problems?.region && (
            <p className="problem" id="region-problem">
              {problems.region}
            </p>
          )}
        </div>
        <Field
          {...shared("digital_address")}
          label="Digital address (optional)"
          hint="From GhanaPostGPS, such as GA-123-4567."
          autoComplete="off"
        />
        <div className="form-end">
          <button className="button" type="submit" disabled={busy}>
            Save address
          </button>
          <Link to={next}>Cancel</Link>
        </div>
      </Form>
    </div>
  );
}
