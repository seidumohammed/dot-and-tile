import { api, load, origin, patience } from "../api.server";
import { Results } from "../components/Results";
import { readFilters } from "../filters";
import { describePage } from "../seo";
import type { Route } from "./+types/category";

export async function loader({ params, request }: Route.LoaderArgs) {
  const { q: _, ...query } = readFilters(new URL(request.url).searchParams);
  const page = await load(
    api.GET("/api/categories/{slug}", {
      params: { path: { slug: params.category }, query },
      ...patience(),
    }),
  );
  return { ...page, plain: Object.keys(query).length === 0, origin };
}

export const meta: Route.MetaFunction = ({ loaderData }) =>
  loaderData
    ? describePage({
        title: `${loaderData.category.name} | Dot & Tile`,
        description: loaderData.category.blurb,
        path: `/shop/${loaderData.category.slug}`,
        origin: loaderData.origin,
        picture: loaderData.listing.products[0]?.picture.name,
        index: loaderData.plain,
      })
    : [];

export default function Category({ loaderData }: Route.ComponentProps) {
  const { category, listing } = loaderData;
  const oneKind = new Set(listing.products.map((product) => product.kind)).size === 1;
  return (
    <div className="page">
      <h1>{category.name}</h1>
      <p className="lead">{category.blurb}</p>
      <Results listing={listing} title={oneKind ? "pattern" : "name"} />
    </div>
  );
}
