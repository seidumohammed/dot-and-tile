import { API } from "../api.server";

/** Say the shop is up only if the API behind it is up too. The database is left asleep. */
export async function loader() {
  const up = await fetch(new URL("/healthz", API), { signal: AbortSignal.timeout(2000) }).then(
    (response) => response.ok,
    () => false,
  );
  return Response.json({ status: up ? "ok" : "the API is down" }, { status: up ? 200 : 503 });
}
