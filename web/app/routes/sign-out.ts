import { redirect } from "react-router";
import { api, patience } from "../api.server";
import { keysFrom, send, signedOutCookie } from "../visit.server";
import type { Route } from "./+types/sign-out";

// Only a form can sign someone out. A link could be followed by accident or by a page that
// loads links ahead of time.
export const loader = () => redirect("/account");

export async function action({ request }: Route.ActionArgs) {
  const headers = await keysFrom(request);
  await send(request, api.DELETE("/api/session", { headers, ...patience() }));
  return redirect("/", { headers: { "Set-Cookie": await signedOutCookie() } });
}
