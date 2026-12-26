import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { cedis } from "../../money";
import { privatePage } from "../../private";
import { staffLoad } from "../../staff.server";
import type { Route } from "./+types/refunds";

export const meta: Route.MetaFunction = () => privatePage("Refunds to look at, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) => api.GET("/api/staff/refunds", { headers, ...patience() }));

export default function Refunds({ loaderData: refunds }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>Refunds to look at</h1>
      <p className="lead">Money that is owed and has not gone. Open the order to see it.</p>
      {refunds.length === 0 && <p>Every refund is on its way or paid.</p>}
      <ul className="orders">
        {refunds.map((one, index) => (
          <li key={index}>
            <Link to={`/staff/orders/${one.number}`}>{one.number}</Link>
            <span>{one.failed ? "Paystack could not pay it" : "Paystack is not answering"}</span>
            <span />
            <span className="price">{cedis(one.amount)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
