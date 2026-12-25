import type { MetaDescriptor } from "react-router";

type Page = {
  title: string;
  description: string;
  /** The one address this page should be known by, starting with a slash. */
  path: string;
  /** The site's address. Missing when the API is down, and then the links are left out. */
  origin: string | undefined;
  /** The start of a picture's file name. */
  picture?: string;
  /** Turn off for searches and filters, which are countless versions of the same page. */
  index?: boolean;
};

/** Describe a page for search engines and for links shared in messages. */
export function describePage(page: Page): MetaDescriptor[] {
  const { title, description, path, origin, picture = "cushion-harbour-grid", index = true } = page;
  const tags: MetaDescriptor[] = [
    { title },
    { name: "description", content: description },
    { property: "og:title", content: title },
    { property: "og:description", content: description },
    { property: "og:site_name", content: "Dot & Tile" },
    { property: "og:type", content: "website" },
  ];
  if (origin) {
    tags.push(
      { tagName: "link", rel: "canonical", href: origin + path },
      { property: "og:url", content: origin + path },
      { property: "og:image", content: `${origin}/pictures/${picture}-share.jpg` },
      { name: "twitter:card", content: "summary_large_image" },
    );
  }
  if (!index) tags.push({ name: "robots", content: "noindex, follow" });
  return tags;
}
