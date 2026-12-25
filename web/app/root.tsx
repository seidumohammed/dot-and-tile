import figtree from "@fontsource-variable/figtree/files/figtree-latin-wght-normal.woff2?url";
import familjen from "@fontsource-variable/familjen-grotesk/files/familjen-grotesk-latin-wght-normal.woff2?url";
import "@fontsource-variable/familjen-grotesk";
import "@fontsource-variable/figtree";
import type { ReactNode } from "react";
import {
  isRouteErrorResponse,
  Link,
  Links,
  Meta,
  NavLink,
  Outlet,
  Scripts,
  ScrollRestoration,
  type ShouldRevalidateFunctionArgs,
  useLocation,
  useRouteLoaderData,
} from "react-router";
import type { Route } from "./+types/root";
import { loadMenu, origin } from "./api.server";
import { Icon } from "./components/Icon";
import { SearchBox } from "./components/SearchBox";
import { StaffHeader } from "./components/StaffHeader";
import { readMe } from "./visit.server";
import "./app.css";

export const links: Route.LinksFunction = () => [
  { rel: "icon", href: "/icon.svg", type: "image/svg+xml" },
  ...[figtree, familjen].map((href) => ({
    rel: "preload",
    href,
    as: "font",
    type: "font/woff2",
    crossOrigin: "anonymous" as const,
  })),
];

export async function loader({ request }: Route.LoaderArgs) {
  const [menu, me] = await Promise.all([loadMenu(), readMe(request)]);
  return { ...menu, me, origin };
}

export const headers: Route.HeadersFunction = () => ({
  // The top of every page shows the shopper's own basket, so no shared copy may be kept.
  "Cache-Control": "private, no-cache",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  // Stay out of searches until the shop can take orders.
  ...(process.env.ALLOW_INDEXING === "true" ? {} : { "X-Robots-Tag": "noindex" }),
});

// The menu is the same on every page, so moving between pages does not fetch it again. Only a
// sent form can change who is signed in or how full the basket is.
export const shouldRevalidate = ({ formMethod }: ShouldRevalidateFunctionArgs) =>
  formMethod !== undefined && formMethod !== "GET";

export function Layout({ children }: { children: ReactNode }) {
  // Missing when the API is down. The page still needs its header then.
  const menu = useRouteLoaderData<typeof loader>("root");
  const inStaffArea = /^\/staff(\/|$)/.test(useLocation().pathname);
  const atWork = inStaffArea && menu?.me.role;
  return (
    <html lang="en-GB">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <Meta />
        <Links />
      </head>
      <body>
        <a className="skip" href="#main">
          Skip to the main part
        </a>
        {atWork ? <StaffHeader role={atWork} /> : <Header menu={menu} />}
        <main id="main" tabIndex={-1}>
          {children}
        </main>
        {!atWork && <Footer menu={menu} />}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

type Menu = ReturnType<typeof useRouteLoaderData<typeof loader>>;

function Header({ menu }: { menu: Menu }) {
  const count = menu?.me.basket_count ?? 0;
  return (
    <header className="top">
      <Link className="logo" to="/">
        <svg viewBox="0 0 44 20" aria-hidden="true">
          <circle cx="10" cy="10" r="10" />
          <rect x="24" width="20" height="20" />
        </svg>
        Dot &amp; Tile
      </Link>
      <nav className="kinds" aria-label="Shop">
        <ul>
          {menu?.categories.map(({ slug, name }) => (
            <li key={slug}>
              <NavLink to={`/shop/${slug}`} prefetch="intent">
                {name}
              </NavLink>
            </li>
          ))}
          <li>
            <NavLink to="/shop" end prefetch="intent">
              All
            </NavLink>
          </li>
        </ul>
      </nav>
      <SearchBox />
      <nav className="yours" aria-label="Yours">
        <NavLink to={menu?.me.email ? "/account" : "/sign-in"}>
          <Icon name="person" />
          {menu?.me.email ? "Account" : "Sign in"}
        </NavLink>
        <NavLink to="/basket">
          <Icon name="bag" />
          Basket
          {count > 0 && (
            <span className="basket-count">
              {count}
              <span className="unseen">{count === 1 ? " item" : " items"}</span>
            </span>
          )}
        </NavLink>
      </nav>
    </header>
  );
}

function Footer({ menu }: { menu: Menu }) {
  return (
    <footer className="bottom">
      <div className="bottom-words">
        <p className="bottom-name">Dot &amp; Tile</p>
        <p>
          We are getting ready to open. Until then payments are tests: no money moves and
          nothing is sent.
        </p>
      </div>
      <nav aria-labelledby="bottom-shop">
        <h2 id="bottom-shop">Shop</h2>
        <ul>
          {menu?.categories.map(({ slug, name }) => (
            <li key={slug}>
              <Link to={`/shop/${slug}`}>{name}</Link>
            </li>
          ))}
          <li>
            <Link to="/shop">Everything</Link>
          </li>
        </ul>
      </nav>
      <nav aria-labelledby="bottom-yours">
        <h2 id="bottom-yours">Yours</h2>
        <ul>
          <li>
            <Link to="/account">Account</Link>
          </li>
          <li>
            <Link to="/wish-list">Wish list</Link>
          </li>
          <li>
            <Link to="/basket">Basket</Link>
          </li>
          <li>
            <Link to="/privacy">Privacy</Link>
          </li>
        </ul>
      </nav>
    </footer>
  );
}

export default function App() {
  return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const status = isRouteErrorResponse(error) ? error.status : 500;
  if (status === 403) {
    return (
      <div className="page message">
        <title>Not part of your role | Dot &amp; Tile</title>
        <h1>This is not part of your role</h1>
        <p>Ask an owner of the shop if you need it for your work.</p>
        <Link className="button" to="/staff">
          Back to the staff area
        </Link>
      </div>
    );
  }
  const missing = status === 404;
  return (
    <div className="page message">
      <title>{missing ? "Page not found | Dot & Tile" : "Something went wrong | Dot & Tile"}</title>
      <h1>{missing ? "We can’t find that page" : "The shop is not answering"}</h1>
      <p>
        {missing
          ? "It may have moved, or the address may have a typing mistake."
          : "This is our fault, not yours. Wait a minute, then load the page again."}
      </p>
      <Link className="button" to="/shop" reloadDocument={!missing}>
        See everything we make
      </Link>
    </div>
  );
}
