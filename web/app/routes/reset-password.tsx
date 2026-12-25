import { data, Form, Link, redirect, useNavigation } from "react-router";
import { api, patience } from "../api.server";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { privateHeaders, privatePage } from "../private";
import { field, keysFrom, send, signedInCookies } from "../visit.server";
import type { Route } from "./+types/reset-password";

export const headers: Route.HeadersFunction = (args) => {
  const headers = new Headers(privateHeaders(args));
  // The address holds a secret, so do not pass it on to any other page.
  headers.set("Referrer-Policy", "no-referrer");
  return headers;
};
export const meta: Route.MetaFunction = () => privatePage("Choose a new password");

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const answer = await send(
    request,
    api.POST("/api/password-resets/use", {
      body: {
        key: new URL(request.url).searchParams.get("key") ?? "",
        new: field(form, "new"),
      },
      headers: await keysFrom(request),
      ...patience(),
    }),
  );
  if (!answer.ok) return data({ problems: answer.problems }, { status: answer.status });
  throw redirect("/account", { headers: await signedInCookies(answer.body.key) });
}

export default function ResetPassword({ actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Choose a new password</h1>
      <p className="lead">This signs you out everywhere else.</p>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form ?? problems?.key}</FormProblem>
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
            Save and sign in
          </button>
          <Link to="/forgot-password">Ask for a new link</Link>
        </div>
      </Form>
    </div>
  );
}
