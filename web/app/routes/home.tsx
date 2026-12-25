import { Link, redirect, useRouteLoaderData } from "react-router";
import { api, load, origin, patience } from "../api.server";
import { PatternStrip, tile } from "../components/PatternStrip";
import { Picture } from "../components/Picture";
import { ProductGrid } from "../components/ProductGrid";
import type { loader as rootLoader } from "../root";
import { describePage } from "../seo";
import type { Route } from "./+types/home";

const FIRST_PATTERN = "harbour-grid";

export async function loader({ request }: Route.LoaderArgs) {
  const slug = new URL(request.url).searchParams.get("pattern") ?? FIRST_PATTERN;
  const page = api.GET("/api/patterns/{slug}", { params: { path: { slug } }, ...patience() });
  // An old or mistyped pattern should still land on a working home page.
  const missing = await page.then(({ response }) => response.status === 404, () => false);
  if (missing && slug !== FIRST_PATTERN) throw redirect("/");
  return { ...(await load(page)), origin };
}

export const meta: Route.MetaFunction = ({ loaderData }) =>
  describePage({
    title: "Dot & Tile: everyday things in loud patterns",
    description:
      "Pick a pattern and see it on cushions, tote bags, mugs, tees, notebooks and posters.",
    path: "/",
    origin: loaderData?.origin,
    picture: loaderData?.products[0]?.picture.name,
  });

export default function Home({ loaderData }: Route.ComponentProps) {
  const { pattern, products, not_made } = loaderData;
  const menu = useRouteLoaderData<typeof rootLoader>("root");
  const [main] = products;
  return (
    <>
      <PatternStrip
        label="Patterns"
        chosen={pattern.slug}
        items={(menu?.patterns ?? []).map(({ slug, name }) => ({
          slug,
          name,
          to: `/?pattern=${slug}`,
        }))}
      />
      <section className="hero">
        <div className="hero-words">
          <h1>
            Pick a pattern. <br />
            Put it on something.
          </h1>
          <p>
            Eight patterns, six everyday things. Choose a pattern above and the whole page is
            reprinted in it.
          </p>
          <Link className="button" to="/shop">
            See everything
          </Link>
        </div>
        {main && (
          <Link className="hero-picture" to={`/products/${main.slug}`}>
            <Picture
              name={main.picture.name}
              alt={main.name}
              sizes="(min-width: 760px) 50vw, 100vw"
              first
            />
          </Link>
        )}
      </section>
      <div className="band" style={tile(pattern.slug)} />
      <section className="page" aria-labelledby="printed">
        <h2 id="printed">Printed in {pattern.name}</h2>
        <p className="lead">{pattern.story}</p>
        <ProductGrid products={products} title="kind" across={3} />
        {not_made.length > 0 && (
          <p className="note">
            Not made in {pattern.name}: {not_made.join(", ").toLowerCase()}.
          </p>
        )}
      </section>
    </>
  );
}
