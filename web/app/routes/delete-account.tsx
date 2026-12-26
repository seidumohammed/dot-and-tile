import { data, Form, Link, redirect, useNavigation } from "react-router";
import { api, patience } from "../api.server";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { privateHeaders, privatePage } from "../private";
import { field, membersOnly, send, signedOutCookie } from "../visit.server";
import type { Route } from "./+types/delete-account";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Delete your account");

export async function loader({ request }: Route.LoaderArgs) {
  return { email: (await membersOnly(request)).me.email };
}

export async function action({ request }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const password = field(await request.formData(), "password");
  const answer = await send(
    request,
    api.POST("/api/account/delete", { body: { password }, headers, ...patience() }),
  );
  if (!answer.ok) return data({ problems: answer.problems }, { status: answer.status });
  throw redirect("/", { headers: { "Set-Cookie": await signedOutCookie() } });
}

export default function DeleteAccount({ loaderData, actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Delete your account</h1>
      <p className="lead">
        This removes {loaderData.email}, your addresses, basket and wish list. Orders stay in
        our records without your name, number or address. A paid order that has not left is
        cancelled and refunded. It cannot be undone.
      </p>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form}</FormProblem>
        <Field
          name="password"
          label="Your password"
          type="password"
          autoComplete="current-password"
          problem={problems?.password}
          required
        />
        <div className="form-end">
          <button className="button button-danger" type="submit" disabled={busy}>
            Delete my account
          </button>
          <Link to="/account">Keep it</Link>
        </div>
      </Form>
    </div>
  );
}
