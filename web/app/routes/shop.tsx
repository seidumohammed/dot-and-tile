import { api, load, origin, patience } from "../api.server";
import { Results } from "../components/Results";
import { readFilters } from "../filters";
import { describePage } from "../seo";
import type { Route } from "./+types/shop";

export async function loader({ request }: Route.LoaderArgs) {
  const query = readFilters(new URL(request.url).searchParams);
  const listing = await load(api.GET("/api/products", { params: { query }, ...patience() }));
  return { listing, words: query.q ?? null, plain: Object.keys(query).length === 0, origin };
}

export const meta: Route.MetaFunction = ({ loaderData }) =>
  describePage({
    title: loaderData?.words
      ? `${loaderData.words} | Dot & Tile search`
      : "Everything we make | Dot & Tile",
    description: "Every cushion, tote bag, mug, tee, notebook and poster, in every pattern.",
    path: "/shop",
    origin: loaderData?.origin,
    index: loaderData?.plain,
  });

export default function Shop({ loaderData: { listing, words } }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>{words ? `Results for “${words}”` : "Everything we make"}</h1>
      {listing.corrected && (
        <p className="lead">
          Nothing matched that spelling, so these are results for “{listing.corrected}”.
        </p>
      )}
      <Results listing={listing} />
    </div>
  );
}
