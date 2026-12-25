import { Form, useLocation } from "react-router";

export function SearchBox() {
  const { pathname, search } = useLocation();
  const words = pathname === "/shop" ? (new URLSearchParams(search).get("q") ?? "") : "";
  return (
    <Form className="search" action="/shop" role="search">
      <label className="unseen" htmlFor="search">
        Search the shop
      </label>
      {/* The key starts the box again when the address changes, for example on Back. */}
      <input
        key={words}
        id="search"
        type="search"
        name="q"
        defaultValue={words}
        placeholder="Search"
        maxLength={80}
        enterKeyHint="search"
      />
      <button type="submit" aria-label="Search">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="10" cy="10" r="6.5" />
          <path d="M15 15l6 6" />
        </svg>
      </button>
    </Form>
  );
}
