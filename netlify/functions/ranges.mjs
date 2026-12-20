// GET /.netlify/functions/ranges
// Returns the full list of tested ranges = committed (GitHub) + pending (buffer),
// merged. The participant's program downloads this on start and every 2 hours to
// skip blocks that were already tested by anyone.
import { getStore } from "@netlify/blobs";
import { json, mergeHex, readGitHubRanges, BLOCK } from "./_lib.mjs";

export default async () => {
  const committed = await readGitHubRanges();
  let all = [...committed];
  let dbg = { committed: committed.length, pending_blobs: 0, pending_faixas: 0, err: null };
  try {
    const store = getStore("pending");
    const { blobs } = await store.list();
    dbg.pending_blobs = blobs.length;
    for (const b of blobs) {
      const o = await store.get(b.key, { type: "json" });
      if (o && Array.isArray(o.faixas)) { all = all.concat(o.faixas); dbg.pending_faixas += o.faixas.length; }
    }
  } catch (e) { dbg.err = String(e); }
  return json({ puzzle: 71, block: BLOCK, faixas: mergeHex(all), _debug: dbg });
};
