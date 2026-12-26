import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { Pages } from "../../components/Pages";
import { clock, day, RETURN_REASON } from "../../orders";
import { privatePage } from "../../private";
import { pageOf, staffLoad } from "../../staff.server";
import type { Route } from "./+types/returns";

export const meta: Route.MetaFunction = () => privatePage("Returns, staff area");

const SHELF = {
  asked: { name: "To answer", empty: "No return is waiting for an answer." },
  agreed: { name: "Coming back", empty: "Nothing is on its way back." },
  received: { name: "Arrived", empty: "Nothing has come back yet." },
  refused: { name: "Refused", empty: "Nothing has been refused." },
};
type Shelf = keyof typeof SHELF;

export async function loader({ request }: Route.LoaderArgs) {
  const search = new URL(request.url).searchParams;
  const asked = search.get("status") ?? "";
  const status: Shelf = Object.hasOwn(SHELF, asked) ? (asked as Shelf) : "asked";
  const page = await staffLoad(request, (headers) =>
    api.GET("/api/staff/returns", {
      params: { query: { status, page: pageOf(search) } },
      headers,
      ...patience(),
    }),
  );
  return { ...page, status };
}

export default function Returns({ loaderData: { returns, more, status } }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>Returns</h1>
      <nav className="tabs after" aria-label="Returns by state">
        {(Object.keys(SHELF) as Shelf[]).map((shelf) => (
          <Link key={shelf} to={`?status=${shelf}`} aria-current={shelf === status ? "page" : undefined}>
            {SHELF[shelf].name}
          </Link>
        ))}
      </nav>
      {returns.length === 0 && <p className="after">{SHELF[status].empty}</p>}
      <ul className="orders">
        {returns.map((one) => (
          <li key={one.id}>
            <Link to={`/staff/orders/${one.number}`}>{one.number}</Link>
            <span>{RETURN_REASON[one.reason]}</span>
            <span>
              {day(one.at)}, {clock(one.at)}
            </span>
            <span className="price">{one.pieces === 1 ? "1 piece" : `${one.pieces} pieces`}</span>
          </li>
        ))}
      </ul>
      <Pages more={more} />
    </div>
  );
}
