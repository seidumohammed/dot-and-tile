import { data, Form, redirect, useNavigation } from "react-router";
import { api, load, patience } from "../../api.server";
import { Field, FormProblem, useFirstProblem } from "../../components/Field";
import { safeNext } from "../../next";
import { privatePage } from "../../private";
import { staffSend } from "../../staff.server";
import { field, membersOnly } from "../../visit.server";
import type { Route } from "./+types/password";

export const meta: Route.MetaFunction = () => privatePage("Enter your password");

const nextOf = (request: Request) =>
  safeNext(new URL(request.url).searchParams.get("next") ?? "/staff");

export async function loader({ request }: Route.LoaderArgs) {
  const { headers } = await membersOnly(request);
  const me = await load(api.GET("/api/staff/me", { headers, ...patience() }));
  if (me.proved) throw redirect(nextOf(request));
  return { email: me.email };
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const answer = await staffSend(request, (headers) =>
    api.POST("/api/staff/proof", {
      body: { password: field(form, "password") },
      headers,
      ...patience(),
    }),
  );
  if (answer.ok) return redirect(nextOf(request));
  return data({ problems: answer.problems }, { status: answer.status });
}

export default function StaffPassword({ loaderData, actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  const form = useFirstProblem(problems);
  return (
    <div className="page narrow">
      <h1>Is it still you?</h1>
      <p className="lead">
        This area shows people’s addresses, so it asks for your password every 12 hours.
      </p>
      <Form method="post" className="form" ref={form} noValidate>
        <FormProblem>{problems?.form}</FormProblem>
        <input
          type="email"
          name="email"
          autoComplete="username"
          value={loaderData.email}
          readOnly
          hidden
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
          Continue
        </button>
      </Form>
    </div>
  );
}
