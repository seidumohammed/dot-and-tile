import type { HeadersFunction, MetaDescriptor } from "react-router";

/** Nobody but the shopper should keep a copy of these pages, not even their own browser. */
export const privateHeaders: HeadersFunction = ({ parentHeaders }) => {
  const headers = new Headers(parentHeaders);
  headers.set("Cache-Control", "no-store");
  return headers;
};

export const privatePage = (title: string): MetaDescriptor[] => [
  { title: `${title} | Dot & Tile` },
  { name: "robots", content: "noindex" },
];
