import { Outlet } from "react-router";
import { privateHeaders } from "../../private";

// The pages below have no headers of their own, so they all get these.
export const headers = privateHeaders;

export default function Staff() {
  return <Outlet />;
}
