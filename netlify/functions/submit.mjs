// POST /.netlify/functions/submit
// A participant's program sends the ranges it tested. We buffer them in Netlify
// Blobs; the scheduled "flush" commits them to GitHub every 2 hours.
import { getStore } from "@netlify/blobs";
import { json, cleanPairs } from "./_lib.mjs";

export default async (req) => {
  if (req.method === "OPTIONS") return json({ ok: true });
  if (req.method !== "POST") return json({ error: "POST only" }, 405);

  let body;
  try { body = await req.json(); } catch { return json({ error: "bad json" }, 400); }

  const faixas = cleanPairs(body.faixas);
  if (!faixas.length) return json({ ok: true, stored: 0 });

  const store = getStore("pending");
  const key = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  await store.setJSON(key, {
    faixas,
    modo: String(body.modo || ""),
    regiao: String(body.regiao || ""),
    ts: Date.now(),
  });
  return json({ ok: true, stored: faixas.length });
};
