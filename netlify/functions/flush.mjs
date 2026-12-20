// Scheduled every 2 hours: commit buffered ranges to GitHub, then clear the buffer.
// Only this (and the token-protected "publish") touches the GitHub token.
import { flushPending } from "./_lib.mjs";

export const config = { schedule: "0 */2 * * *" };   // at minute 0, every 2 hours

export default async () => {
  const r = await flushPending();
  return new Response(`flushed ${r.flushed} submission(s); ${r.total} total ranges; committed=${r.committed}`);
};
