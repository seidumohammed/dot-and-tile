import { Link, useSearchParams } from "react-router";

/** Links to the next and the previous page of a long list. */
export function Pages({ more }: { more: boolean }) {
  const [search] = useSearchParams();
  const page = Number(search.get("page")) || 1;
  if (page === 1 && !more) return null;
  const to = (number: number) => {
    const next = new URLSearchParams(search);
    next.set("page", String(number));
    return `?${next}`;
  };
  return (
    <nav className="pages" aria-label="Pages">
      {page > 1 && <Link to={to(page - 1)}>Previous page</Link>}
      {more && <Link to={to(page + 1)}>Next page</Link>}
    </nav>
  );
}
