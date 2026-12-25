import { Form, Link, useLocation, useNavigation } from "react-router";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { alreadyIn, enter } from "../enter.server";
import { privateHeaders, privatePage } from "../private";
import type { Route } from "./+types/sign-up";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Create an account");

export async function loader({ request }: Route.LoaderArgs) {
  await alreadyIn(request);
  return null;
}

export const action = ({ request }: Route.ActionArgs) => enter(request, "/api/account");

export default function SignUp({ actionData }: Route.ComponentProps) {
  const { search } = useLocation();
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Create an account</h1>
      <p className="lead">
        Have one already? <Link to={`/sign-in${search}`}>Sign in</Link>
      </p>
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
        <Field
          name="password"
          label="Password"
          hint="At least 12 characters. A few words work well."
          type="password"
          autoComplete="new-password"
          problem={problems?.password}
          required
        />
        <button className="button" type="submit" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </button>
        <p className="note">
          We use your details only to run your account. <Link to="/privacy">Read how</Link>.
        </p>
      </Form>
    </div>
  );
}
