import { API } from "../api.server";
import type { Route } from "./+types/paystack";

const MOST_BYTES = 100_000;

export const loader = () => new Response(null, { status: 404 });

/**
 * Pass Paystack's messages on to the API, which has no public address. The signature covers
 * the exact bytes, so they are not read or changed here.
 */
export async function action({ request }: Route.ActionArgs) {
  const parts: Uint8Array<ArrayBuffer>[] = [];
  let size = 0;
  const reader = request.body?.getReader();
  for (let part = await reader?.read(); part?.value; part = await reader?.read()) {
    size += part.value.length;
    if (size > MOST_BYTES) return new Response(null, { status: 413 });
    parts.push(part.value);
  }
  try {
    const answer = await fetch(new URL("/api/paystack", API), {
      method: "POST",
      body: new Blob(parts),
      headers: { "X-Paystack-Signature": request.headers.get("X-Paystack-Signature") ?? "" },
      signal: AbortSignal.timeout(20_000),
    });
    return new Response(null, { status: answer.ok ? 200 : answer.status });
  } catch (error) {
    // Paystack sends a message again when it gets an error.
    console.error("The API did not take a message from Paystack", error);
    return new Response(null, { status: 503 });
  }
}
