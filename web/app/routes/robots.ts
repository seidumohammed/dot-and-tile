import { origin } from "../api.server";

// Nothing is blocked here. Pages that should stay out of search say so themselves, and a
// search engine can only read that if it is allowed to open them.
export const loader = () =>
  new Response(`User-agent: *\nAllow: /\n\nSitemap: ${origin}/sitemap.xml\n`, {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
