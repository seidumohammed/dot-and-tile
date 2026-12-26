import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { privatePage } from "../../private";
import { staffLoad } from "../../staff.server";
import type { Route } from "./+types/today";

export const meta: Route.MetaFunction = () => privatePage("Today, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) => api.GET("/api/staff/home", { headers, ...patience() }));

export default function Today({ loaderData: home, matches }: Route.ComponentProps) {
  const role = matches[0].loaderData.me.role;
  return (
    <div className="page">
      <h1>What needs doing</h1>
      <ul className="jobs">
        <Job count={home.to_pack} to="orders" one="order to pack" many="orders to pack" />
        <Job
          count={home.to_send}
          to="orders?status=packed"
          one="packed order waiting for a rider"
          many="packed orders waiting for a rider"
        />
        <Job
          count={home.on_the_way}
          to="orders?status=sent"
          one="order on its way"
          many="orders on their way"
        />
        <Job
          count={home.returns_asked}
          to="returns"
          one="return to answer"
          many="returns to answer"
        />
        <Job
          count={home.returns_coming}
          to="returns?status=agreed"
          one="return on its way back"
          many="returns on their way back"
        />
        {!!home.refunds_stuck && (
          <Job
            count={home.refunds_stuck}
            to="refunds"
            one="refund that needs you"
            many="refunds that need you"
          />
        )}
        <Job
          count={home.sold_out}
          to="stock?only=sold_out"
          one="item sold out"
          many="items sold out"
        />
        <Job
          count={home.low}
          to="stock?only=low"
          one="item with 5 or fewer left"
          many="items with 5 or fewer left"
        />
        {role !== "packer" && (
          <Job
            count={home.hidden}
            to="products"
            one="product hidden from the shop"
            many="products hidden from the shop"
          />
        )}
      </ul>
    </div>
  );
}

type JobProps = { count: number | null; to: string; one: string; many: string };

function Job({ count, to, one, many }: JobProps) {
  if (count === null) return null;
  return (
    <li>
      <Link to={`/staff/${to}`} className={count === 0 ? "is-none" : undefined}>
        <strong>{count}</strong> <span>{count === 1 ? one : many}</span>
      </Link>
    </li>
  );
}
