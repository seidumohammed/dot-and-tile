import { Form, Link, useLocation, useNavigation } from "react-router";
import { Field, FormProblem, useFirstProblem } from "../components/Field";
import { alreadyIn, enter } from "../enter.server";
import { privateHeaders, privatePage } from "../private";
import type { Route } from "./+types/sign-in";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Sign in");

export async function loader({ request }: Route.LoaderArgs) {
  await alreadyIn(request);
  return null;
}

export const action = ({ request }: Route.ActionArgs) => enter(request, "/api/session");

export default function SignIn({ actionData }: Route.ComponentProps) {
  const { search } = useLocation();
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Sign in</h1>
      <p className="lead">
        New here? <Link to={`/sign-up${search}`}>Create an account</Link>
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
          type="password"
          autoComplete="current-password"
          problem={problems?.password}
          required
        />
        <button className="button" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p>
          <Link to="/forgot-password">Forgotten your password?</Link>
        </p>
      </Form>
    </div>
  );
}
