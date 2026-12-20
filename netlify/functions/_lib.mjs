// Shared helpers for the Puzzle #71 central server (Netlify Functions).
// Range bounds are handled as HEX STRINGS (no "0x"), because the keys exceed
// JavaScript's safe integer limit (2^53) — we use BigInt internally.
import { getStore } from "@netlify/blobs";

export const BLOCK = 262144;
const LOW  = 1n << 70n;
const HIGH = 1n << 71n;        // exclusive

export function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json", "access-control-allow-origin": "*" },
  });
}

// Validate + normalize incoming [startHex, endHex] pairs to clean hex strings.
export function cleanPairs(pairs) {
  const out = [];
  for (const p of pairs || []) {
    try {
      const a = BigInt("0x" + String(p[0]).replace(/^0x/, ""));
      const b = BigInt("0x" + String(p[1]).replace(/^0x/, ""));
      if (a >= LOW && b <= HIGH && a < b) out.push([a.toString(16), b.toString(16)]);
    } catch { /* skip malformed */ }
  }
  return out;
}

// Merge overlapping/adjacent intervals. Input/output: array of [hex, hex].
export function mergeHex(pairs) {
  const iv = (pairs || [])
    .map((p) => [BigInt("0x" + p[0]), BigInt("0x" + p[1])])
    .filter((x) => x[0] < x[1]);
  iv.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  const out = [];
  for (const [s, e] of iv) {
    if (out.length && s <= out[out.length - 1][1]) {
      if (e > out[out.length - 1][1]) out[out.length - 1][1] = e;
    } else {
      out.push([s, e]);
    }
  }
  return out.map(([s, e]) => [s.toString(16), e.toString(16)]);
}

// Read the committed ranges.json from GitHub. Uses the authenticated contents API
// when a token is present (always fresh — no CDN cache, so flush never merges against
// a stale copy); falls back to the public raw URL otherwise.
export async function readGitHubRanges() {
  const owner = process.env.GH_OWNER, repo = process.env.GH_REPO;
  const branch = process.env.GH_BRANCH || "main";
  const path = process.env.GH_PATH || "server/ranges.json";
  const token = process.env.GITHUB_TOKEN;
  if (!owner || !repo) return [];
  try {
    let text;
    if (token) {
      const api = `https://api.github.com/repos/${owner}/${repo}/contents/${path}?ref=${branch}`;
      const r = await fetch(api, {
        headers: {
          Authorization: `Bearer ${token}`,
          "User-Agent": "puzzle71-server",
          Accept: "application/vnd.github.raw+json",
        },
        cache: "no-store",
      });
      if (r.status !== 200) return [];
      text = await r.text();
    } else {
      const url = `https://raw.githubusercontent.com/${owner}/${repo}/${branch}/${path}`;
      const r = await fetch(url, { cache: "no-store" });
      if (r.status !== 200) return [];
      text = await r.text();
    }
    const j = JSON.parse(text);
    return Array.isArray(j.faixas) ? j.faixas : [];
  } catch {
    return [];
  }
}

// Commit the merged ranges.json back to GitHub (needs GITHUB_TOKEN, server-side only).
export async function writeGitHubRanges(faixas) {
  const owner = process.env.GH_OWNER, repo = process.env.GH_REPO;
  const branch = process.env.GH_BRANCH || "main";
  const path = process.env.GH_PATH || "server/ranges.json";
  const token = process.env.GITHUB_TOKEN;
  if (!owner || !repo || !token) throw new Error("missing GH_OWNER/GH_REPO/GITHUB_TOKEN");
  const api = `https://api.github.com/repos/${owner}/${repo}/contents/${path}`;
  const headers = {
    Authorization: `Bearer ${token}`,
    "User-Agent": "puzzle71-server",
    Accept: "application/vnd.github+json",
  };
  let sha;
  const g = await fetch(`${api}?ref=${branch}`, { headers });
  if (g.status === 200) sha = (await g.json()).sha;
  const content = Buffer.from(
    JSON.stringify({ block: BLOCK, updated: new Date().toISOString(), faixas }, null, 0)
  ).toString("base64");
  const body = { message: `update tested ranges (${faixas.length} intervals)`, content, branch };
  if (sha) body.sha = sha;
  const p = await fetch(api, { method: "PUT", headers, body: JSON.stringify(body) });
  if (!p.ok) throw new Error(`github write failed ${p.status}: ${await p.text()}`);
}

// Take everything buffered in Blobs, merge with what is committed, write ONE commit
// to GitHub (only if changed), then clear the buffer. Used by the scheduled flush
// and by the manual "publish" endpoint.
export async function flushPending() {
  const store = getStore("pending");
  const { blobs } = await store.list();
  const committed = await readGitHubRanges();
  let all = [...committed];
  const keys = [];
  for (const b of blobs) {
    const o = await store.get(b.key, { type: "json" });
    if (o && Array.isArray(o.faixas)) all = all.concat(o.faixas);
    keys.push(b.key);
  }
  const merged = mergeHex(all);
  let committedChanged = false;
  if (merged.length !== committed.length || JSON.stringify(merged) !== JSON.stringify(committed)) {
    await writeGitHubRanges(merged);
    committedChanged = true;
  }
  for (const k of keys) await store.delete(k);
  return { flushed: keys.length, total: merged.length, committed: committedChanged };
}
