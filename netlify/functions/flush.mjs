// Scheduled every 2 hours: take everything buffered, merge with what is already
// committed, and write ONE commit to GitHub. Then clear the buffer. Only this
// function holds the GitHub token (as a Netlify environment variable).
import { getStore } from "@netlify/blobs";
import { mergeHex, readGitHubRanges, writeGitHubRanges } from "./_lib.mjs";

export const config = { schedule: "0 */2 * * *" };   // at minute 0, every 2 hours

export default async () => {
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

  // Only write if something actually changed, to avoid empty commits.
  if (merged.length !== committed.length || JSON.stringify(merged) !== JSON.stringify(committed)) {
    await writeGitHubRanges(merged);
  }
  for (const k of keys) await store.delete(k);

  return new Response(`flushed ${keys.length} submission(s); ${merged.length} total ranges.`);
};
