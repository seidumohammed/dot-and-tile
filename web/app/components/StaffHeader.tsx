import { Link, NavLink } from "react-router";
import type { Me } from "../visit.server";

type Role = NonNullable<Me["role"]>;

const LINKS: { to: string; name: string; for: Role[] }[] = [
  { to: "/staff", name: "Today", for: ["owner", "packer", "editor"] },
  { to: "/staff/orders", name: "Orders", for: ["owner", "packer"] },
  { to: "/staff/stock", name: "Stock", for: ["owner", "packer", "editor"] },
  { to: "/staff/products", name: "Products", for: ["owner", "editor"] },
  { to: "/staff/team", name: "Team", for: ["owner"] },
  { to: "/staff/activity", name: "Activity", for: ["owner"] },
];

/** Shows the pages of this role. The API is what really stops the others. */
export function StaffHeader({ role }: { role: Role }) {
  return (
    <header className="top">
      <Link className="logo" to="/staff">
        <svg viewBox="0 0 44 20" aria-hidden="true">
          <circle cx="10" cy="10" r="10" />
          <rect x="24" width="20" height="20" />
        </svg>
        Dot &amp; Tile
        <span className="staff-mark">Staff</span>
      </Link>
      <nav className="staff-links kinds" aria-label="Staff area">
        <ul>
          {LINKS.filter((link) => link.for.includes(role)).map(({ to, name }) => (
            <li key={to}>
              <NavLink to={to} end={to === "/staff"}>
                {name}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <nav className="yours" aria-label="Yours">
        <Link to="/">Shop</Link>
        <Link to="/account">Account</Link>
      </nav>
    </header>
  );
}
