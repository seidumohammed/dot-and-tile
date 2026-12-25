import { Link, redirect, useRouteLoaderData } from "react-router";
import { api, load, origin, patience } from "../api.server";
import { PatternPicker, tile } from "../components/PatternPicker";
import { Picture } from "../components/Picture";
import { cedis } from "../money";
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

// One picture for each type, each in a different pattern.
const TYPE_PICTURES: Record<string, string> = {
  cushions: "cushion-orange-peel",
  bags: "tote-kite-tail-natural",
  mugs: "mug-market-day",
  tees: "tee-paper-moon-white",
  paper: "notebook-ring-road",
};

/**
 * A big tile and five small ones fill a square of three by three. On a phone they are two
 * across, and a seventh tile of plain pattern fills the last space.
 */
const TILES = 6;

export default function Home({ loaderData }: Route.ComponentProps) {
  const { pattern, products, not_made } = loaderData;
  const menu = useRouteLoaderData<typeof rootLoader>("root");
  const blanks = Math.max(1, TILES + 1 - products.length);
  return (
    <>
      <section className="hero">
        <div className="hero-words">
          <h1>
            Pick a pattern. <br />
            Put it on something.
          </h1>
          <p className="hero-lead">
            Cushions, bags, mugs, tees and paper, in eight loud patterns. Choose one and see it on
            everything.
          </p>
          <div className="hero-pick">
            <p>
              Pattern: <strong>{pattern.name}</strong>
            </p>
            <PatternPicker
              label="Patterns"
              chosen={pattern.slug}
              items={(menu?.patterns ?? []).map(({ slug, name }) => ({
                slug,
                name,
                to: `/?pattern=${slug}`,
              }))}
            />
            <p className="note">
              {pattern.story}
              {not_made.length > 0 && ` Not made as a ${not_made.join(" or ").toLowerCase()}.`}
            </p>
          </div>
          <div className="hero-go">
            <Link className="button" to={`/shop?pattern=${pattern.slug}`}>
              Shop {pattern.name}
            </Link>
            <Link to="/shop">See everything</Link>
          </div>
        </div>
        <ul className="wall" aria-label={`Printed in ${pattern.name}`}>
          {products.slice(0, TILES).map((product, i) => (
            <li key={product.kind}>
              <Link to={`/products/${product.slug}`} prefetch="intent">
                <Picture
                  name={product.picture.name}
                  alt=""
                  sizes={
                    i === 0
                      ? "(min-width: 1500px) 540px, (min-width: 960px) 37vw, 100vw"
                      : "(min-width: 1500px) 270px, (min-width: 960px) 19vw, 50vw"
                  }
                  first={i === 0}
                />
                <span className="wall-label">
                  <strong>{product.kind}</strong>
                  <span className="price">
                    {product.has_price_range && "From "}
                    {cedis(product.lowest_price)}
                  </span>
                </span>
              </Link>
            </li>
          ))}
          {Array.from({ length: blanks }, (_, i) => (
            <li key={i} className="wall-blank" style={tile(pattern.slug)} aria-hidden="true" />
          ))}
        </ul>
      </section>

      <section className="page" aria-labelledby="types">
        <h2 id="types">Shop by type</h2>
        <ul className="types">
          {menu?.categories.map(({ slug, name, blurb }) => (
            <li key={slug} className="card">
              <Link to={`/shop/${slug}`} prefetch="intent">
                {TYPE_PICTURES[slug] && (
                  <Picture
                    name={TYPE_PICTURES[slug]}
                    alt=""
                    sizes="(min-width: 1500px) 265px, (min-width: 760px) 19vw, 50vw"
                  />
                )}
                <span className="card-name">{name}</span>
              </Link>
              <p className="note">{blurb}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="page prints" aria-labelledby="prints">
        <h2 id="prints">All eight patterns</h2>
        <ul>
          {menu?.patterns.map(({ slug, name, story }) => (
            <li key={slug} className="card">
              <Link to={`/shop?pattern=${slug}`} prefetch="intent">
                <span className="print-large" style={tile(slug)} />
                <span className="card-name">{name}</span>
              </Link>
              <p className="note">{story}</p>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
