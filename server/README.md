# Central server (Netlify)

A tiny service that collects **tested ranges** from everyone running the program, serves
the merged list, and commits it to GitHub **every 2 hours**. Only this server holds the
GitHub token — the downloadable program never does.

## How it works
```
participant's program --POST /api/submit--> server (buffers in Netlify Blobs)
                                               |
                                 every 2h (scheduled flush.mjs)
                                               v
                                     1 commit to GitHub: server/ranges.json
participant's program --GET /api/ranges--> merged list (committed + buffered)
```

## Files
- `netlify/functions/submit.mjs` — receives ranges, buffers them.
- `netlify/functions/ranges.mjs` — returns the merged list.
- `netlify/functions/flush.mjs` — scheduled every 2h; commits to GitHub and clears the buffer.
- `netlify/functions/_lib.mjs` — shared helpers (BigInt merge, GitHub read/write).
- `server/ranges.json` — the committed list (starts empty).
- `netlify.toml`, `package.json` — Netlify config and dependency (`@netlify/blobs`).

## Deploy (once)
1. Push this repository to GitHub.
2. On Netlify: **Add new site → Import from GitHub**, pick this repo. Build command can be
   empty; publish directory `public`; functions directory `netlify/functions` (already in
   `netlify.toml`).
3. In **Site settings → Environment variables**, add:
   | Variable | Value |
   |---|---|
   | `GITHUB_TOKEN` | a GitHub **fine-grained token** with *Contents: read & write* on this repo only |
   | `GH_OWNER` | your GitHub username/org |
   | `GH_REPO` | this repository's name |
   | `GH_BRANCH` | `main` (or your default branch) |
   | `GH_PATH` | `server/ranges.json` |
4. Deploy. The scheduled flush runs automatically every 2 hours. You can also trigger it
   once from the Netlify **Functions** tab to test.

> **Security:** the `GITHUB_TOKEN` lives only here, as a Netlify environment variable. It is
> never shipped in the program people download. Scope it to *this repo only* and to
> *Contents* permission — nothing else.

## Point the program at your server
Participants set one environment variable before running the miner:
```
# Windows (PowerShell)
$env:PUZZLE71_SERVER = "https://YOUR-SITE.netlify.app/api"
python minerador/puzzle71_torrent.py
```
With no server set, the program just keeps its local `tested_ranges.csv` (still works).
