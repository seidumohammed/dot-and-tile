import { useEffect, useRef } from "react";
import { Link } from "react-router";

export type StripItem = {
  slug: string;
  name: string;
  /** Where choosing the pattern leads. Null when the item is not made in it. */
  to: string | null;
};

type Props = { label: string; items: StripItem[]; chosen: string };

export function tile(slug: string) {
  return { backgroundImage: `url(/pictures/tile-${slug}.webp)` };
}

export function PatternStrip({ label, items, chosen }: Props) {
  const list = useRef<HTMLUListElement>(null);

  // On a phone the strip is wider than the screen, so bring the chosen pattern into view.
  useEffect(() => {
    const strip = list.current;
    const item = strip?.querySelector<HTMLElement>("[aria-current]")?.parentElement;
    if (!strip || !item) return;
    strip.scrollLeft = item.offsetLeft - (strip.clientWidth - item.offsetWidth) / 2;
  }, [chosen]);

  return (
    <nav className="strip" aria-label={label}>
      <ul ref={list}>
        {items.map(({ slug, name, to }) => (
          <li key={slug}>
            {to === null ? (
              <span className="strip-item is-missing">
                <span className="strip-print" style={tile(slug)} />
                <span className="strip-name">
                  {name} <small>not made</small>
                </span>
              </span>
            ) : (
              <Link
                className="strip-item"
                to={to}
                aria-current={slug === chosen ? "true" : undefined}
                prefetch="intent"
                preventScrollReset
                viewTransition
              >
                <span className="strip-print" style={tile(slug)} />
                <span className="strip-name">{name}</span>
              </Link>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
