/** The sign-in page, with a note of where to go afterwards and what to save there. */
export function signInAddress(next: string, save?: string): string {
  const query = new URLSearchParams({ next });
  if (save) query.set("save", save);
  return `/sign-in?${query}`;
}

/**
 * Where to go after signing in. The address comes from the page's address, so anyone could
 * have written it. Anything outside this shop is ignored, or a link to our sign-in page could
 * end on a copy of the shop that asks for the password again.
 */
export function safeNext(value: string | null): string {
  const home = "https://shop.invalid";
  if (!value?.startsWith("/")) return "/account";
  let url;
  try {
    url = new URL(value, home);
  } catch {
    return "/account";
  }
  return url.origin === home ? url.pathname + url.search : "/account";
}
