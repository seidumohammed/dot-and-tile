import createClient from "openapi-fetch";
import { data } from "react-router";
import type { components, paths } from "./schema";

export type Card = components["schemas"]["ProductCard"];
export type Listing = components["schemas"]["Listing"];
export type Menu = components["schemas"]["CatalogueOut"];
export type Product = components["schemas"]["ProductOut"];

// Only this server talks to the API, so the API needs no public address.
export const API = process.env.API_URL ?? "http://127.0.0.1:8050";
export const api = createClient<paths>({ baseUrl: API });

/**
 * Stop waiting after ten seconds, so a slow API cannot hold a page open for ever. The free
 * database sleeps when idle, and the first visitor waits while it wakes.
 */
export const patience = (time = 10_000) => ({ signal: AbortSignal.timeout(time) });

/** Return the page data, or stop with the right error page. */
export async function load<T>(
  request: Promise<{ data?: T; response: Response }>,
): Promise<T> {
  let result;
  try {
    result = await request;
  } catch (error) {
    console.error("The API did not answer", error);
    throw data(null, { status: 503 });
  }
  if (result.response.status === 404) throw data(null, { status: 404 });
  if (result.data === undefined) {
    console.error("The API answered", result.response.status, result.response.url);
    throw data(null, { status: 503 });
  }
  return result.data;
}

const MENU_LIFE = 60_000;
let kept: { menu: Menu; until: number } | null = null;

/** The menu is on every page and rarely changes, so ask for it once a minute at most. */
export async function loadMenu(): Promise<Menu> {
  if (!kept || kept.until < Date.now()) {
    kept = {
      menu: await load(api.GET("/api/menu", patience())),
      until: Date.now() + MENU_LIFE,
    };
  }
  return kept.menu;
}

/** The public address of the site. Render sets the second name by itself. */
export const origin = (
  process.env.SITE_URL ??
  process.env.RENDER_EXTERNAL_URL ??
  "http://localhost:5680"
).replace(/\/$/, "");
