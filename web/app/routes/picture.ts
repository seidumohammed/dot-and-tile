import { API, patience } from "../api.server";
import type { Route } from "./+types/picture";

// The shop's own pictures are files of this website. Ones that staff upload are kept by the
// API, and their names start with "u-". A name is never used twice, so browsers may keep them.
const UPLOADED = /^u-[0-9a-f]{24}-(?:(?:400|800|1200)\.webp|share\.jpg)$/;

export async function loader({ params }: Route.LoaderArgs) {
  if (!UPLOADED.test(params.file)) return new Response(null, { status: 404 });
  const answer = await fetch(`${API}/api/pictures/${params.file}`, patience()).catch(() => null);
  if (!answer?.ok) return new Response(null, { status: answer?.status === 404 ? 404 : 503 });
  return new Response(answer.body, {
    headers: {
      "Content-Type": answer.headers.get("Content-Type") ?? "image/webp",
      "Cache-Control": "public, max-age=31536000, immutable",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
