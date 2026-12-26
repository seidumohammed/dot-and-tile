import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { Finder } from "../../components/Finder";
import { Pages } from "../../components/Pages";
import { clock, day } from "../../orders";
import { privatePage } from "../../private";
import { ANY_STATE, SHELVES, STAFF_STATE } from "../../staff";
import { pageOf, staffLoad } from "../../staff.server";
import type { Route } from "./+types/orders";

export const meta: Route.MetaFunction = () => privatePage("Orders, staff area");

export async function loader({ request }: Route.LoaderArgs) {
  const search = new URL(request.url).searchParams;
  const status = SHELVES.find((shelf) => shelf === search.get("status")) ?? "paid";
  const find = (search.get("find") ?? "").slice(0, 80);
  const page = await staffLoad(request, (headers) =>
    api.GET("/api/staff/orders", {
      params: { query: { status, find, page: pageOf(search) } },
      headers,
      ...patience(),
    }),
  );
  return { ...page, status, find };
}

const EMPTY = {
  paid: "Nothing to pack. New orders appear here once they are paid.",
  packed: "Nothing is waiting for a rider.",
  sent: "Nothing is on its way.",
  delivered: "Nothing has been delivered yet.",
};

export default function StaffOrders({ loaderData }: Route.ComponentProps) {
  const { orders, more, status, find } = loaderData;
  return (
    <div className="page">
      <h1>Orders</h1>
      <div className="finder">
        <nav className="tabs" aria-label="Orders by state">
          {SHELVES.map((shelf) => (
            <Link
              key={shelf}
              to={`?status=${shelf}`}
              aria-current={!find && shelf === status ? "page" : undefined}
            >
              {STAFF_STATE[shelf]}
            </Link>
          ))}
        </nav>
        <Finder label="Find an order by its number" hint="Order number" start={find} />
      </div>
      {orders.length === 0 && (
        <p className="after">{find ? `No order starts with “${find}”.` : EMPTY[status]}</p>
      )}
      <ul className="orders">
        {orders.map((order) => (
          <li key={order.number}>
            <Link to={order.number}>{order.number}</Link>
            <span>
              {find ? ANY_STATE[order.status] : order.region}
            </span>
            <span>
              {day(order.placed_at)}, {clock(order.placed_at)}
            </span>
            <span className="price">{order.pieces === 1 ? "1 piece" : `${order.pieces} pieces`}</span>
          </li>
        ))}
      </ul>
      <Pages more={more} />
      <p className="after">
        <Link to="/staff/returns">Returns</Link>
      </p>
    </div>
  );
}
