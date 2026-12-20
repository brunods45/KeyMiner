// POST /.netlify/functions/publish  (manual "publish now")
// Same as the scheduled flush, but you can trigger it on demand. Protected by a
// secret you set in Netlify as the ADMIN_KEY environment variable; the caller must
// send it in the "x-admin-key" header. Without ADMIN_KEY set, the endpoint is off.
import { json, flushPending } from "./_lib.mjs";

export default async (req) => {
  // GET = safe diagnostic: tells you whether ADMIN_KEY reached the server (no value shown).
  if (req.method === "GET") {
    return json({ adminKeyConfigured: !!process.env.ADMIN_KEY });
  }
  if (req.method !== "POST") return json({ error: "POST only" }, 405);
  const key = req.headers.get("x-admin-key");
  if (!process.env.ADMIN_KEY || key !== process.env.ADMIN_KEY) {
    return json({ error: "forbidden" }, 403);
  }
  const r = await flushPending();
  return json({ ok: true, ...r });
};
