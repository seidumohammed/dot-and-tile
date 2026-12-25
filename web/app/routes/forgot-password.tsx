import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../api.server";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { privateHeaders, privatePage } from "../private";
import { field, send } from "../visit.server";
import type { Route } from "./+types/forgot-password";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Forgotten password");

export async function action({ request }: Route.ActionArgs) {
  const email = field(await request.formData(), "email");
  const answer = await send(
    request,
    api.POST("/api/password-resets", { body: { email }, ...patience() }),
  );
  if (!answer.ok) {
    return data({ problems: answer.problems, email, sent: false }, { status: answer.status });
  }
  return { problems: undefined, email, sent: true };
}

export default function ForgotPassword({ actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  if (actionData?.sent) {
    return (
      <div className="page narrow">
        <h1>Check your email</h1>
        <p className="lead" role="status">
          If there is an account for {actionData.email}, a link is on its way. It works for an
          hour.
        </p>
        <p className="after">Nothing there? Look in your spam folder, or check the spelling.</p>
      </div>
    );
  }
  return (
    <div className="page narrow">
      <h1>Forgotten password</h1>
      <p className="lead">We will email you a link to choose a new one.</p>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form}</FormProblem>
        <Field
          name="email"
          label="Email"
          type="email"
          autoComplete="email"
          defaultValue={actionData?.email}
          problem={problems?.email}
          required
        />
        <div className="form-end">
          <button className="button" type="submit" disabled={busy}>
            Email me a link
          </button>
          <Link to="/sign-in">Back to sign in</Link>
        </div>
      </Form>
    </div>
  );
}
