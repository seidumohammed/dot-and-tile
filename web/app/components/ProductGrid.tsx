import { Link } from "react-router";
import type { Card } from "../api.server";
import { cedis } from "../money";
import { Picture } from "./Picture";
import { SaveButton } from "./SaveButton";

type Props = {
  products: Card[];
  /** What to call each card. Leave out the part the page heading already says. */
  title?: "name" | "kind" | "pattern";
  /** Cards in a row on wide screens. */
  across?: 3 | 4 | 5;
  /** Show a button on each card that takes it off the wish list. */
  saving?: boolean;
};

/** Open the product in the colour on the card, when that is not its usual first colour. */
function address({ slug, colours, picture }: Card) {
  const usual = picture.colour === null || picture.colour === colours[0]?.slug;
  return `/products/${slug}${usual ? "" : `?colour=${picture.colour}`}`;
}

export function ProductGrid({ products, title = "name", across = 4, saving = false }: Props) {
  return (
    <ul className={`grid grid-${across}`}>
      {products.map((product) => (
        <li key={product.slug} className="card">
          <Link to={address(product)} prefetch="intent">
            <Picture
              name={product.picture.name}
              alt=""
              sizes={`(min-width: 1500px) ${Math.round(1400 / across)}px, (min-width: 760px) ${Math.round(100 / Math.min(across, 4))}vw, 50vw`}
            />
            <span className="card-name">
              {product[title]}
              {title !== "name" && (
                <span className="unseen">
                  {title === "kind" ? ` in ${product.pattern}` : ` ${product.kind}`}
                </span>
              )}
            </span>
          </Link>
          <p className="card-facts">
            <span className="price">
              {product.has_price_range && "From "}
              {cedis(product.lowest_price)}
            </span>
            {product.colours.length > 1 && (
              <span className="dots">
                <span className="unseen">{product.colours.length} colours</span>
                {product.colours.map(({ slug, swatch }) => (
                  <span key={slug} style={{ backgroundColor: swatch }} />
                ))}
              </span>
            )}
          </p>
          {product.availability === "low" && <p className="tag tag-low">Only a few left</p>}
          {product.availability === "sold_out" && <p className="tag">Sold out</p>}
          {saving && <SaveButton slug={product.slug} name={product.name} />}
        </li>
      ))}
    </ul>
  );
}
