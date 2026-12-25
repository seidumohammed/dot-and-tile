import { Link } from "react-router";
import type { Route } from "./+types/privacy";

export const meta: Route.MetaFunction = () => [
  { title: "Privacy | Dot & Tile" },
  { name: "description", content: "What Dot & Tile keeps about you, why, and for how long." },
];

export const loader = () => ({ contact: process.env.CONTACT_EMAIL ?? null });

export default function Privacy({ loaderData: { contact } }: Route.ComponentProps) {
  return (
    <div className="page narrow words">
      <h1>Privacy</h1>
      <p className="lead">What we keep about you, why, and for how long.</p>

      <h2>What we keep</h2>
      <dl>
        <dt>Your email and password</dt>
        <dd>
          To sign you in, to check that the email is yours, and to send you a link if you forget your password. We store a
          scrambled form of the password, so we cannot read it. Kept until you delete your
          account.
        </dd>
        <dt>Addresses you save</dt>
        <dd>
          A name, mobile number and address for deliveries. Kept until you remove them or delete
          your account.
        </dd>
        <dt>Your basket and wish list</dt>
        <dd>
          So they are there when you come back. A basket without an account stops working after
          60 days and is then cleared.
        </dd>
        <dt>Sign-in attempts</dt>
        <dd>
          To stop people guessing passwords. We count them for up to a day and clear old ones
          when someone next signs in. They hold a scrambled form of the email that was typed.
        </dd>
      </dl>

      <h2>Cookies</h2>
      <p>
        We use two. One keeps you signed in for 30 days, and one remembers a basket for 60 days
        when you have no account. The shop needs both to work. We use no advertising or tracking
        cookies.
      </p>

      <h2>Who else handles it</h2>
      <p>
        We do not sell your details. Three companies run parts of the shop for us: Render runs
        the website and Neon stores the data, both in Frankfurt, Germany. Brevo sends our emails.
        Like most hosts, they may keep technical records of visits, such as network addresses.
      </p>

      <h2>Your choices</h2>
      <p>
        You can change or remove addresses in <Link to="/account">your account</Link>, and{" "}
        <Link to="/account/delete">delete the account</Link> with everything in it at any time.
        Neon keeps short-term backups, so deleted details can stay in those a little longer.
      </p>
      {contact && (
        <p>
          For a copy of your details, a correction or any question, write to{" "}
          <a href={`mailto:${contact}`}>{contact}</a>.
        </p>
      )}
    </div>
  );
}
