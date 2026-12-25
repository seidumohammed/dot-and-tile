import { data } from "react-router";

export function loader() {
  throw data(null, { status: 404 });
}

// A route needs a component to show the shop's own error page.
export default () => null;
