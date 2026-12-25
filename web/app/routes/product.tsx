import { Link, type ShouldRevalidateFunctionArgs, useSearchParams } from "react-router";
import { api, load, origin, patience, type Product } from "../api.server";
import { findVariant, linkWith, priceText, readChoice, stockText } from "../choice";
import { AddToBasket } from "../components/AddToBasket";
import { PatternPicker } from "../components/PatternPicker";
import { Picture } from "../components/Picture";
import { ProductGrid } from "../components/ProductGrid";
import { SaveButton } from "../components/SaveButton";
import { describePage } from "../seo";
import type { Route } from "./+types/product";

export async function loader({ params }: Route.LoaderArgs) {
  const product = await load(
    api.GET("/api/products/{slug}", {
      params: { path: { slug: params.product } },
      ...patience(),
    }),
  );
  return { product, origin };
}

// Choosing a size or colour only changes the address. The product is already here.
export const shouldRevalidate = ({ currentParams, nextParams }: ShouldRevalidateFunctionArgs) =>
  currentParams.product !== nextParams.product;

export const meta: Route.MetaFunction = ({ loaderData }) => {
  if (!loaderData) return [];
  const { product, origin } = loaderData;
  return [
    ...describePage({
      title: `${product.name} | Dot & Tile`,
      description: product.description,
      path: `/products/${product.slug}`,
      origin,
      picture: product.pictures[0]?.name,
    }),
    { "script:ld+json": structuredData(product, origin) },
  ];
};

/** The product in the form search engines read, as schema.org describes it. */
function structuredData(product: Product, origin: string) {
  const prices = product.variants.map(({ price }) => price);
  const cedisOnly = (pesewas: number) => (pesewas / 100).toFixed(2);
  const available = product.variants.some((v) => v.availability !== "sold_out");
  return {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    description: product.description,
    category: product.category.name,
    image: product.pictures.map(({ name }) => `${origin}/pictures/${name}-1200.webp`),
    offers: {
      "@type": "AggregateOffer",
      priceCurrency: "GHS",
      lowPrice: cedisOnly(Math.min(...prices)),
      highPrice: cedisOnly(Math.max(...prices)),
      offerCount: product.variants.length,
      availability: `https://schema.org/${available ? "InStock" : "OutOfStock"}`,
    },
  };
}

export default function ProductPage({ loaderData: { product } }: Route.ComponentProps) {
  const [search] = useSearchParams();
  const choice = readChoice(product, search);
  const stock = stockText(choice);
  const colour = product.colours.find(({ slug }) => slug === choice.colour);

  const pictures = product.pictures.filter(
    (picture) => picture.colour === null || picture.colour === choice.colour,
  );
  const closeUp = search.get("view") === "close";
  const shown = pictures[closeUp ? pictures.length - 1 : 0];

  // Options are links, so they work before scripts load and can be opened in a new tab.
  const option = { replace: true, preventScrollReset: true } as const;

  return (
    <div className="page">
      <div className="product">
        <div className="product-pictures">
          {shown && (
            <Picture
              key={shown.name}
              name={shown.name}
              alt={shown.alt}
              sizes="(min-width: 1240px) 680px, (min-width: 760px) 56vw, 100vw"
              first
            />
          )}
          <ul className="thumbs" aria-label="Pictures">
            {pictures.map((picture, i) => (
              <li key={picture.name}>
                <Link
                  to={linkWith(search, { view: i === 0 ? null : "close" }) || "?"}
                  aria-current={picture === shown ? "true" : undefined}
                  {...option}
                >
                  <Picture name={picture.name} alt={picture.alt} sizes="80px" />
                </Link>
              </li>
            ))}
          </ul>
        </div>

        <div className="product-words">
          <p className="crumb">
            <Link to="/shop">Shop</Link>
            <span aria-hidden="true">/</span>
            <Link to={`/shop/${product.category.slug}`}>{product.category.name}</Link>
          </p>
          <h1>{product.name}</h1>
          <p className="price price-large">{priceText(product, choice)}</p>
          <p>{product.description}</p>

          <div className="options">
            <h2>
              Pattern: <span>{product.pattern.name}</span>
            </h2>
            <PatternPicker
              label={`${product.kind} in other patterns`}
              chosen={product.pattern.slug}
              items={product.patterns.map(({ slug, name, product: other }) => ({
                slug,
                name,
                to: other && `/products/${other}${linkWith(search, {})}`,
              }))}
            />
          </div>

          {colour && (
            <div className="options">
              <h2 id="colours">
                Colour: <span>{colour.name}</span>
              </h2>
              <ul aria-labelledby="colours">
                {product.colours.map(({ slug, name, swatch }) => (
                  <li key={slug}>
                    <Link
                      className="swatch"
                      to={linkWith(search, { colour: slug, view: null })}
                      aria-current={slug === choice.colour ? "true" : undefined}
                      {...option}
                    >
                      <span style={{ backgroundColor: swatch }} />
                      {name}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="options">
            <h2 id="sizes">
              {choice.size ? "Size: " : "Size"}
              {choice.size && <span>{choice.size}</span>}
            </h2>
            <ul aria-labelledby="sizes">
              {product.sizes.map((size) => {
                const variant = findVariant(product, choice.colour, size);
                const gone = !variant || variant.availability === "sold_out";
                return (
                  <li key={size}>
                    <Link
                      className={gone ? "size is-gone" : "size"}
                      to={linkWith(search, { size })}
                      aria-current={size === choice.size ? "true" : undefined}
                      {...option}
                    >
                      {size}
                      {gone && <span className="unseen"> (sold out)</span>}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>

          <p className={`stock stock-${stock.tone}`} role="status">
            {stock.text}
          </p>
          <AddToBasket product={product} choice={choice} />
          <SaveButton slug={product.slug} name={product.name} />

          <div className="product-facts">
            <h2>Good to know</h2>
            <p>{product.details}</p>
          </div>
        </div>
      </div>

      {product.also_in_pattern.length > 0 && (
        <section aria-labelledby="also">
          <h2 id="also">Also in {product.pattern.name}</h2>
          <ProductGrid products={product.also_in_pattern} title="kind" across={5} />
        </section>
      )}
    </div>
  );
}
