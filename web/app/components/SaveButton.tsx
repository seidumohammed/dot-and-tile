import { useFetcher, useLocation, useRouteLoaderData } from "react-router";
import type { loader } from "../root";

type Props = { slug: string; name: string };

/** Add a product to the wish list, or take it off. */
export function SaveButton({ slug, name }: Props) {
  const fetcher = useFetcher();
  const { pathname, search } = useLocation();
  const root = useRouteLoaderData<typeof loader>("root");
  const saved = root?.me.wished.includes(slug) ?? false;
  // Show the choice straight away, before the answer arrives.
  const sent = fetcher.formData?.get("intent");
  const shown = sent ? sent === "save" : saved;
  return (
    <fetcher.Form method="post" action="/wish-list">
      <input type="hidden" name="slug" value={slug} />
      {/* A guest signs in first, then comes back to this page and size. */}
      <input type="hidden" name="from" value={pathname + search} />
      <input type="hidden" name="intent" value={shown ? "remove" : "save"} />
      <button className="save" type="submit" aria-pressed={shown}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 20 4.5 12.6a4.7 4.7 0 0 1 6.6-6.6l.9.9.9-.9a4.7 4.7 0 0 1 6.6 6.6z" />
        </svg>
        {shown ? "On your wish list" : "Add to wish list"}
        <span className="unseen">: {name}</span>
      </button>
    </fetcher.Form>
  );
}
