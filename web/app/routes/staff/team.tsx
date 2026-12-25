import { data, Form, useNavigation } from "react-router";
import { api, patience } from "../../api.server";
import { Field, FormProblem } from "../../components/Field";
import { day } from "../../orders";
import { privatePage } from "../../private";
import { problemsFor, ROLE, ROLE_WORDS, type Result } from "../../staff";
import { staffLoad, staffSend } from "../../staff.server";
import { field, type Keys } from "../../visit.server";
import type { Route } from "./+types/team";

type Role = keyof typeof ROLE;
const ROLES = Object.keys(ROLE) as Role[];

export const meta: Route.MetaFunction = () => privatePage("Team, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) => api.GET("/api/staff/team", { headers, ...patience() }));

const DONE: Record<string, string> = {
  add: "They can open the staff area from their account page now.",
  role: "The role is changed.",
  remove: "They can no longer open the staff area.",
};

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const of = field(form, "intent");
  // The API checks that this is a role.
  const role = field(form, "role") as Role;
  const inPath = { params: { path: { account_id: Number(field(form, "id")) || 0 } } };
  const change = (headers: Keys) => {
    const rest = { headers, ...patience() };
    if (of === "remove") return api.DELETE("/api/staff/team/{account_id}", { ...inPath, ...rest });
    if (of === "role") {
      return api.PUT("/api/staff/team/{account_id}", { ...inPath, body: { role }, ...rest });
    }
    return api.POST("/api/staff/team", { body: { email: field(form, "email"), role }, ...rest });
  };
  const answer = await staffSend<unknown>(request, change);
  const result: Result = answer.ok ? { of, done: DONE[of] } : { of, problems: answer.problems };
  return data(result, { status: answer.ok ? 200 : answer.status });
}

export default function Team({ loaderData: members, actionData }: Route.ComponentProps) {
  const busy = useNavigation().formMethod === "POST";
  const adding = problemsFor(actionData, "add");
  return (
    <div className="page">
      <h1>Team</h1>
      <p className="done" role="status">
        {actionData?.done}
      </p>
      <FormProblem>{actionData?.problems?.form}</FormProblem>
      <div className="work">
        <section aria-labelledby="people">
          <h2 id="people">People</h2>
          <ul className="rows">
            {members.map((member) => (
              <li className="stacks" key={member.id}>
                <div>
                  <span className="note">{member.email}</span>
                  {member.is_me && " (you)"}
                  <p className="note">Since {day(member.added_at)}</p>
                </div>
                <Form method="post" key={member.role} preventScrollReset>
                  <input type="hidden" name="id" value={member.id} />
                  <select
                    name="role"
                    aria-label={`Role of ${member.email}`}
                    defaultValue={member.role}
                  >
                    {ROLES.map((role) => (
                      <option key={role} value={role}>
                        {ROLE[role]}
                      </option>
                    ))}
                  </select>
                  <button
                    className="plain-button"
                    type="submit"
                    name="intent"
                    value="role"
                    disabled={busy}
                  >
                    Save<span className="unseen"> the role of {member.email}</span>
                  </button>
                  <button
                    className="plain-button"
                    type="submit"
                    name="intent"
                    value="remove"
                    disabled={busy}
                  >
                    Remove<span className="unseen"> {member.email}</span>
                  </button>
                </Form>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="add">
          <h2 id="add">Add someone</h2>
          <Form
            method="post"
            className="form"
            key={members.length}
            preventScrollReset
            noValidate
          >
            <Field
              name="email"
              label="Email"
              hint="They need an account here first, with a confirmed email."
              type="email"
              autoComplete="off"
              problem={adding.email}
            />
            <fieldset className="picks">
              <legend>Role</legend>
              {ROLES.toReversed().map((role) => (
                <label className="pick" key={role}>
                  <input type="radio" name="role" value={role} defaultChecked={role === "packer"} />
                  <span>
                    <strong>{ROLE[role]}</strong>
                    <span className="note">{ROLE_WORDS[role]}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <button className="button" type="submit" name="intent" value="add" disabled={busy}>
              Add to the team
            </button>
          </Form>
        </section>
      </div>
    </div>
  );
}
