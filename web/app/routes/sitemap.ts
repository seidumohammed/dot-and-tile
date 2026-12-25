import { api, load, loadMenu, origin, patience } from "../api.server";

export async function loader() {
  const [menu, listing] = await Promise.all([
    loadMenu(),
    load(api.GET("/api/products", patience())),
  ]);
  const pages = [
    "/",
    "/shop",
    ...menu.categories.map(({ slug }) => `/shop/${slug}`),
    ...listing.products.map(({ slug }) => `/products/${slug}`),
  ];
  // Slugs hold only letters, digits and hyphens, so nothing here needs escaping.
  const rows = pages.map((path) => `  <url><loc>${origin}${path}</loc></url>`);
  const body = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...rows,
    "</urlset>",
    "",
  ].join("\n");
  return new Response(body, { headers: { "Content-Type": "application/xml; charset=utf-8" } });
}
