import { data, redirect } from "react-router";
import { api, patience } from "./api.server";
import { safeNext } from "./next";
import { field, keysFrom, readMe, send, signedInCookies } from "./visit.server";

// Signing in and signing up are the same steps with a different question to the API.

export async function alreadyIn(request: Request) {
  if ((await readMe(request)).email) {
    throw redirect(safeNext(new URL(request.url).searchParams.get("next")));
  }
}

export async function enter(request: Request, path: "/api/session" | "/api/account") {
  const form = await request.formData();
  const body = { email: field(form, "email"), password: field(form, "password") };
  const answer = await send(
    request,
    api.POST(path, { body, headers: await keysFrom(request), ...patience() }),
  );
  if (!answer.ok) {
    // The password is not sent back to the page.
    return data({ problems: answer.problems, email: body.email }, { status: answer.status });
  }
  const search = new URL(request.url).searchParams;
  const slug = search.get("save");
  if (slug) {
    // The shopper pressed "Add to wish list" and was asked to sign in first.
    await send(
      request,
      api.PUT("/api/wishes/{slug}", {
        params: { path: { slug } },
        headers: { "X-Session": answer.body.key },
        ...patience(),
      }),
    );
  }
  throw redirect(safeNext(search.get("next")), {
    headers: await signedInCookies(answer.body.key),
  });
}
