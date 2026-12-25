import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { Finder } from "../../components/Finder";
import { Pages } from "../../components/Pages";
import { privatePage } from "../../private";
import { pageOf, staffLoad } from "../../staff.server";
import type { Route } from "./+types/stock";

export const meta: Route.MetaFunction = () => privatePage("Stock, staff area");

const FILTERS = [
  { only: "", name: "Everything" },
  { only: "low", name: "Low" },
  { only: "sold_out", name: "Sold out" },
] as const;

export async function loader({ request }: Route.LoaderArgs) {
  const search = new URL(request.url).searchParams;
  const { only } = FILTERS.find((filter) => filter.only === search.get("only")) ?? FILTERS[0];
  const find = (search.get("find") ?? "").slice(0, 80);
  const page = await staffLoad(request, (headers) =>
    api.GET("/api/staff/stock", {
      params: { query: { only, find, page: pageOf(search) } },
      headers,
      ...patience(),
    }),
  );
  return { ...page, only, find };
}

export default function Stock({ loaderData }: Route.ComponentProps) {
  const { rows, more, only, find } = loaderData;
  return (
    <div className="page">
      <h1>Stock</h1>
      <div className="finder">
        <nav className="tabs" aria-label="Which items">
          {FILTERS.map((filter) => (
            <Link
              key={filter.only}
              to={`?${new URLSearchParams({ only: filter.only, find })}`}
              aria-current={filter.only === only ? "page" : undefined}
            >
              {filter.name}
            </Link>
          ))}
        </nav>
        <Finder
          label="Find an item by its name or code"
          hint="Name or code"
          start={find}
          keep={{ only }}
        />
      </div>
      {rows.length === 0 && <p className="after">Nothing here matches.</p>}
      <ul className="rows">
        {rows.map((row) => (
          <li key={row.sku}>
            <div>
              <Link to={row.sku}>
                {row.name}, {[row.size, row.colour].filter(Boolean).join(", ")}
              </Link>
              <p className="note">{row.sku}</p>
            </div>
            <span>
              <span className="number">{row.on_hand}</span> in stock
              {row.held > 0 && <span className="note">, {row.held} held</span>}
            </span>
          </li>
        ))}
      </ul>
      <Pages more={more} />
    </div>
  );
}
