import { Link } from "react-router";
import { api, patience } from "../../api.server";
import { Picture } from "../../components/Picture";
import { privatePage } from "../../private";
import { staffLoad } from "../../staff.server";
import type { Route } from "./+types/products";

export const meta: Route.MetaFunction = () => privatePage("Products, staff area");

export const loader = ({ request }: Route.LoaderArgs) =>
  staffLoad(request, (headers) => api.GET("/api/staff/products", { headers, ...patience() }));

export default function StaffProducts({ loaderData: products }: Route.ComponentProps) {
  return (
    <div className="page">
      <div className="staff-top">
        <h1>Products</h1>
        <Link className="button" to="new">
          Add a product
        </Link>
      </div>
      <ul className="rows">
        {products.map((product) => (
          <li className="has-thumb" key={product.slug}>
            <div className="thumb">
              {product.picture && <Picture name={product.picture} alt="" sizes="4rem" />}
            </div>
            <div>
              <Link to={product.slug}>{product.name}</Link>
              <p className="note">
                {product.versions === 1 ? "1 version" : `${product.versions} versions`}
              </p>
            </div>
            <div>
              {product.is_listed ? (
                <span>
                  <span className="number">{product.on_hand}</span> in stock
                </span>
              ) : (
                <span className="tag">Hidden</span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
