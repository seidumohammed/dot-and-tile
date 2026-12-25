import { data, Link, redirect } from "react-router";
import { api, load, patience } from "../api.server";
import { ProductGrid } from "../components/ProductGrid";
import { safeNext, signInAddress } from "../next";
import { privateHeaders, privatePage } from "../private";
import { field, keysFrom, membersOnly, readMe, send } from "../visit.server";
import type { Route } from "./+types/wish-list";

export const headers = privateHeaders;
export const meta: Route.MetaFunction = () => privatePage("Your wish list");

export async function loader({ request }: Route.LoaderArgs) {
  const { headers } = await membersOnly(request);
  return { products: await load(api.GET("/api/wishes", { headers, ...patience() })) };
}

export async function action({ request }: Route.ActionArgs) {
  const form = await request.formData();
  const slug = field(form, "slug");
  const remove = field(form, "intent") === "remove";
  if (!(await readMe(request)).email) {
    throw redirect(signInAddress(safeNext(field(form, "from")), remove ? undefined : slug));
  }
  const options = { params: { path: { slug } }, headers: await keysFrom(request), ...patience() };
  const answer = await send(
    request,
    remove ? api.DELETE("/api/wishes/{slug}", options) : api.PUT("/api/wishes/{slug}", options),
  );
  return answer.ok ? null : data({ problems: answer.problems }, { status: answer.status });
}

export default function WishList({ loaderData: { products } }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>Your wish list</h1>
      {products.length === 0 ? (
        <>
          <p className="lead">Nothing here yet. Open a product and choose “Add to wish list”.</p>
          <div className="after">
            <Link className="button" to="/shop">
              See everything we make
            </Link>
          </div>
        </>
      ) : (
        <ProductGrid products={products} saving />
      )}
    </div>
  );
}
