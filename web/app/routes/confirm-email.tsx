import { data, Form, Link, useNavigation } from "react-router";
import { api, patience } from "../api.server";
import { FormProblem } from "../components/Field";
import { privateHeaders, privatePage } from "../private";
import { membersOnly, send } from "../visit.server";
import type { Route } from "./+types/confirm-email";

export const headers: Route.HeadersFunction = (args) => {
  const headers = new Headers(privateHeaders(args));
  // The address holds a secret, so do not pass it on to any other page.
  headers.set("Referrer-Policy", "no-referrer");
  return headers;
};
export const meta: Route.MetaFunction = () => privatePage("Confirm your email");

export async function loader({ request }: Route.LoaderArgs) {
  return (await membersOnly(request)).me;
}

// A button, because some email programs open every link to check it.
export async function action({ request }: Route.ActionArgs) {
  const { headers } = await membersOnly(request);
  const key = new URL(request.url).searchParams.get("key") ?? "";
  const answer = await send(
    request,
    api.POST("/api/account/confirm", { body: { key }, headers, ...patience() }),
  );
  return answer.ok ? null : data({ problems: answer.problems }, { status: answer.status });
}

export default function ConfirmEmail({ loaderData: me, actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const problems = actionData?.problems;
  if (me.confirmed) {
    return (
      <div className="page narrow">
        <h1>Email confirmed</h1>
        <p className="lead" role="status">
          Thank you. {me.email} is yours.
        </p>
        <p className="after">
          <Link className="button" to="/shop">
            Look around the shop
          </Link>
        </p>
      </div>
    );
  }
  return (
    <div className="page narrow">
      <h1>Confirm your email</h1>
      <p className="lead">Is {me.email} yours?</p>
      <Form method="post" className="form">
        <FormProblem>{problems?.form ?? problems?.key}</FormProblem>
        <div className="form-end">
          <button className="button" type="submit" disabled={busy}>
            Yes, confirm it
          </button>
          <Link to="/account">Back to your account</Link>
        </div>
      </Form>
    </div>
  );
}
