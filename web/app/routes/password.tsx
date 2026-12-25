import { data, Form, Link, redirect, useNavigation } from "react-router";
import { api, patience } from "../api.server";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { privateHeaders, privatePage } from "../private";
import { field, membersOnly, send, signedInCookies } from "../visit.server";
import type { Route } from "./+types/password";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Change your password");

export async function loader({ request }: Route.LoaderArgs) {
  await membersOnly(request);
  return null;
}

export async function action({ request }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const form = await request.formData();
  const answer = await send(
    request,
    api.PUT("/api/account/password", {
      body: { current: field(form, "current"), new: field(form, "new") },
      headers,
      ...patience(),
    }),
  );
  if (!answer.ok) return data({ problems: answer.problems }, { status: answer.status });
  throw redirect("/account", { headers: await signedInCookies(answer.body.key) });
}

export default function Password({ actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Change your password</h1>
      <p className="lead">This signs you out everywhere except here.</p>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form}</FormProblem>
        <Field
          name="current"
          label="Current password"
          type="password"
          autoComplete="current-password"
          problem={problems?.current}
          required
        />
        <Field
          name="new"
          label="New password"
          hint="At least 12 characters. A few words work well."
          type="password"
          autoComplete="new-password"
          problem={problems?.new}
          required
        />
        <div className="form-end">
          <button className="button" type="submit" disabled={busy}>
            Change password
          </button>
          <Link to="/account">Cancel</Link>
        </div>
      </Form>
    </div>
  );
}
