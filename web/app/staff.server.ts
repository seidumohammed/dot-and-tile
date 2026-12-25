import { data, redirect } from "react-router";
import { API, api, load, patience } from "./api.server";
import { here, keysFrom, membersOnly, send, type Keys, type Problems } from "./visit.server";

// Every page of the staff area reads and writes through these two. The API decides who may do
// what. Here its answers become pages.

type Answer<T> = Promise<{ data?: T; error?: unknown; response: Response }>;

const problemsOf = (error: unknown) => (error as { problems?: Problems } | undefined)?.problems;

const passwordFirst = (request: Request) =>
  redirect(`/staff/password?${new URLSearchParams({ next: here(request) })}`);

/** Read something for a staff page. */
export async function staffLoad<T>(
  request: Request,
  read: (headers: Keys) => Answer<T>,
): Promise<T> {
  const { headers } = await membersOnly(request);
  return load(
    read(headers).then((answer) => {
      if (answer.response.status === 403) {
        if (problemsOf(answer.error)?.proof) throw passwordFirst(request);
        throw new NotAllowed();
      }
      return answer;
    }),
  ).catch(stop);
}

class NotAllowed extends Error {}

function stop(error: unknown): never {
  throw error instanceof NotAllowed ? data(null, { status: 403 }) : error;
}

/** Send a change. A refusal comes back as words for the form. */
export async function staffSend<T>(request: Request, change: (headers: Keys) => Answer<T>) {
  const answer = await send(request, change(await keysFrom(request)));
  if (!answer.ok && answer.problems.proof) throw passwordFirst(request);
  return answer;
}

export const pageOf = (search: URLSearchParams) =>
  Math.min(Math.max(Math.trunc(Number(search.get("page"))) || 1, 1), 10_000);

/** A little more than the largest picture, for the rest of the form. */
const MOST_BYTES = 10_500_000;

/**
 * Read a form that may hold a picture. The whole form is kept in memory, so this first makes
 * sure that it comes from someone on the team and is not too large.
 */
export async function readBigForm(request: Request): Promise<FormData | null> {
  await staffLoad(request, (headers) => api.GET("/api/staff/me", { headers, ...patience() }));
  if (Number(request.headers.get("Content-Length")) > MOST_BYTES) {
    await letItArrive(request);
    return null;
  }
  return request.formData();
}

/**
 * Take in a form without keeping it. A browser reads the answer only once everything is sent,
 * so an answer in the middle of a file looks to it like a shop that is down.
 */
async function letItArrive(request: Request) {
  const reader = request.body?.getReader();
  let left = 100_000_000;
  while (reader && left > 0) {
    const { done, value } = await reader.read();
    if (done) return;
    left -= value.byteLength;
  }
}

/** Pass a picture on as plain bytes. The API checks what is really inside. */
export async function sendPicture(
  headers: Keys,
  slug: string,
  about: { alt: string; colour: string },
  picture: Blob,
) {
  const response = await fetch(
    `${API}/api/staff/products/${encodeURIComponent(slug)}/pictures?${new URLSearchParams(about)}`,
    {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/octet-stream" },
      body: await picture.arrayBuffer(),
      ...patience(30_000),
    },
  );
  const error = response.ok ? undefined : await response.json().catch(() => undefined);
  return { response, error, data: undefined };
}
