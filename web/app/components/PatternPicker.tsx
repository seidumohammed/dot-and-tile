import { Link } from "react-router";

export type PatternChoice = {
  slug: string;
  name: string;
  /** Where choosing the pattern leads. Null when the item is not made in it. */
  to: string | null;
};

type Props = { label: string; items: PatternChoice[]; chosen: string };

export function tile(slug: string) {
  return { backgroundImage: `url(/pictures/tile-${slug}.webp)` };
}

/** A row of printed tiles. The page around it says the name of the chosen one. */
export function PatternPicker({ label, items, chosen }: Props) {
  return (
    <nav aria-label={label}>
      <ul className="picker">
        {items.map(({ slug, name, to }) => (
          <li key={slug}>
            {to === null ? (
              <span className="print is-missing" style={tile(slug)} title={`${name}: not made`}>
                <span className="unseen">{name}, not made</span>
              </span>
            ) : (
              <Link
                className="print"
                style={tile(slug)}
                to={to}
                title={name}
                aria-current={slug === chosen ? "true" : undefined}
                prefetch="intent"
                preventScrollReset
                viewTransition
              >
                <span className="unseen">{name}</span>
              </Link>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
