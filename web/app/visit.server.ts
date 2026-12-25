import { createCookie, redirect } from "react-router";
import { api, load, origin, patience } from "./api.server";
import type { components } from "./schema";
import { signInAddress } from "./next";

// The browser holds two secrets, and scripts on the page cannot read either. "session" is a
// signed-in browser. "basket" is a guest's basket. The API stores only their hashes.

const DAY = 60 * 60 * 24;
const secure = origin.startsWith("https://");

function keep(name: string, days: number) {
  // Browsers accept a __Host- name only from this exact site over https.
  return createCookie(`${secure ? "__Host-" : ""}${name}`, {
    httpOnly: true,
    // Other sites can link here, but they cannot send forms as the shopper.
    sameSite: "lax",
    secure,
    path: "/",
    maxAge: days * DAY,
  });
}

const session = keep("session", 30);
const basket = keep("basket", 60);

export type Keys = { "X-Session"?: string; "X-Basket"?: string };

const text = (value: unknown) => (typeof value === "string" && value ? value : undefined);

/** Read the secrets from the cookies, as the headers the API expects. */
export async function keysFrom(request: Request): Promise<Keys> {
  const header = request.headers.get("Cookie");
  const signedIn = text(await session.parse(header));
  const guest = text(await basket.parse(header));
  return {
    ...(signedIn && { "X-Session": signedIn }),
    ...(guest && { "X-Basket": guest }),
  };
}

export const keepBasket = (key: string) => basket.serialize(key);

/** Cookies for a browser that has just signed in. Its guest basket has been joined. */
export async function signedInCookies(key: string): Promise<[string, string][]> {
  return [
    ["Set-Cookie", await session.serialize(key)],
    ["Set-Cookie", await basket.serialize("", { maxAge: 0 })],
  ];
}

export const signedOutCookie = () => session.serialize("", { maxAge: 0 });

export type Me = components["schemas"]["Me"];

/** Who is asking? A visitor with no cookies costs no database query. */
export async function readMe(request: Request): Promise<Me> {
  const headers = await keysFrom(request);
  if (Object.keys(headers).length === 0) return { email: null, confirmed: false, role: null, basket_count: 0, wished: [] };
  return load(api.GET("/api/me", { headers, ...patience() }));
}

export type Problems = Record<string, string>;
type Outcome<T> = { ok: true; body: T } | { ok: false; status: number; problems: Problems };

/**
 * Send a change to the API. A problem the shopper can put right comes back as words for the
 * form. Someone who is not signed in is sent to sign in, and then back.
 */
export async function send<T>(
  request: Request,
  change: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<Outcome<T>> {
  let result;
  try {
    result = await change;
  } catch (error) {
    console.error("The API did not answer", error);
    return notAnswering;
  }
  const { response, data, error } = result;
  if (response.ok) return { ok: true, body: data as T };
  const problems = (error as { problems?: Problems } | undefined)?.problems;
  if (!problems) {
    console.error("The API answered", response.status, new URL(response.url).pathname);
    return notAnswering;
  }
  if (response.status === 401 && problems.form === "Sign in first.") {
    throw redirect(signInAddress(here(request)));
  }
  return { ok: false, status: response.status, problems };
}

const notAnswering = {
  ok: false as const,
  status: 503,
  problems: { form: "The shop is not answering. Wait a minute, then try again." },
};

/** Stop a visitor who is not signed in, and bring them back to this page afterwards. */
export async function membersOnly(request: Request): Promise<{ me: Me; headers: Keys }> {
  const me = await readMe(request);
  if (!me.email) throw redirect(signInAddress(here(request)));
  return { me, headers: await keysFrom(request) };
}

export const here = (request: Request) => {
  const { pathname, search } = new URL(request.url);
  return pathname + search;
};

/** Read one text field of a form. */
export function field(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}
