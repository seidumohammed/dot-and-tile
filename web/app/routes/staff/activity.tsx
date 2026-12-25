import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { Pages } from "../../components/Pages";
import { clock, day } from "../../orders";
import { privatePage } from "../../private";
import { pageOf, staffLoad } from "../../staff.server";
import type { Route } from "./+types/activity";

export const meta: Route.MetaFunction = () => privatePage("Activity, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) =>
    api.GET("/api/staff/activity", {
      params: { query: { page: pageOf(new URL(request.url).searchParams) } },
      headers,
      ...patience(),
    }),
  );

export default function Activity({ loaderData: { lines, more } }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>Activity</h1>
      <p className="lead">Everything the team changed, newest first. Nobody can edit this list.</p>
      {lines.length === 0 && <p className="after">Nothing has been changed yet.</p>}
      <ul className="rows">
        {lines.map((line, i) => (
          <li className="stacks" key={i}>
            <div>
              <Link to={line.path}>{line.subject}</Link>
              <p>{line.detail}</p>
              <p className="note">{line.who ?? "Someone who has left"}</p>
            </div>
            <span className="note">
              {day(line.at)}, {clock(line.at)}
            </span>
          </li>
        ))}
      </ul>
      <Pages more={more} />
    </div>
  );
}
