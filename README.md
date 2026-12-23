# Puzzle 71 — Transparent Collaborative Search

> **Languages:** [English](README.md) · [Português](README.pt.md) · [Español](README.es.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Русский](README.ru.md) · [हिन्दी](README.hi.md) · [العربية](README.ar.md) · [বাংলা](README.bn.md) · [Indonesia](README.id.md) · [Italiano](README.it.md) · [한국어](README.ko.md) · [Türkçe](README.tr.md) · [Tiếng Việt](README.vi.md) · [Polski](README.pl.md) · [Українська](README.uk.md) · [فارسی](README.fa.md) · [ไทย](README.th.md)

This repository is the **public, honest** record of a collaborative effort to search for
the private key of the **Bitcoin Puzzle #71** — a public, legitimate challenge created on
purpose by the puzzle's author, with a BTC prize for whoever finds it.

Here we publish **what has already been tested**, the **source code**, and the **rules**.
Nothing is hidden. Anyone can audit.

---

## ⚠️ Honest warning (read before taking part)

The chance of finding the key is **tiny**. This is not an investment, not income, not
profitable mining. It is a mathematical/recreational challenge.

- Puzzle #71's space has **2⁷⁰ ≈ 1.18 × 10²¹** possible keys.
- Even a fast machine (say 200 million keys per second) would take **~187,000 years** to
  sweep it all, and **~1,870 years** just to cover **1%** of the space.
- **Do not spend money** (on electricity, graphics cards, anything) expecting a return.
  Take part only if you find it fun and accept that the likely outcome is **finding nothing**.

If anyone promises guaranteed profit, pay-per-hour for your computing, or asks you to
"trust" the found key to a person — **it's a scam**. See [RULES.md](RULES.md).

---

## The target

| Field | Value |
|---|---|
| Puzzle | #71 |
| Range | `2⁷⁰` to `2⁷¹ − 1` |
| Address | `1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU` |
| hash160 | `f6f5431d25bbf7b12e8add9af5e3475c44a0a5b8` |

How finding a key works (all public and verifiable):

> private key → public key (secp256k1, compressed) → SHA-256 → RIPEMD-160 = hash160
> → if the hash160 matches the target above, you found it.

---

## The program (`minerador/`)

A "torrent-style" searcher: it sweeps blocks of keys and **never repeats a block that was
already tested** (it stores tested ranges and skips them, like a torrent that doesn't
re-download pieces it already has).

In **pool mode** (band 28%–29%) it rotates through 3 phases, ~1 billion keys each:

1. **base** — bottom-up from where the pool stopped.
2. **center** — starts at the middle (28.5%) and opens down and up.
3. **random** — a random spot in the band.

Then it loops back to phase 1. In **free mode** you pick any region (e.g. `89-90`).

**Verified engine.** On every start the program checks its math against **7 already-solved
puzzles** (public keys → public addresses) and refuses to run if any fails:

```
python minerador/puzzle71_torrent.py --verify
```

**Run it:**

```
python minerador/puzzle71_torrent.py                 # pool mode, your OS language
python minerador/puzzle71_torrent.py --lang en       # force English
python minerador/puzzle71_torrent.py --modo livre --regiao 89-90
```

It saves progress to `keyminer.json` and logs the ranges you tested to
`tested_ranges.csv`. It asks for your consent before starting.

---

## GPU mining on AMD (`gpu/`) — much faster

The project now has a **GPU miner written from scratch in OpenCL** (`gpu/`), so **AMD
Radeon** cards (and any OpenCL GPU) can take part. All the secp256k1 math — 256-bit field
arithmetic, the elliptic curve, and the SHA-256 + RIPEMD-160 hashes — runs **inside the
card**; Python only feeds ranges and reads back hits. It plugs into the **same pool**
(band 28%–29%, the same 3 modes, 1 billion keys each) and submits tested ranges to the
same server.

**How it evolved (measured on a Radeon RX 580, 32 CUs):**

| Version | Speed |
|---|---|
| Pure-Python (CPU) | ~0.01–1 M keys/s |
| GPU, naïve (one modular inverse per key) | ~0.9 M keys/s |
| GPU + batch inversion, GRP=8 | ~9 M keys/s |
| GPU + batch inversion, GRP=16 | ~16 M keys/s |
| GPU + batch inversion, GRP=32 (default) | ~24 M keys/s |
| GPU + batch inversion, GRP=64 | ~35 M keys/s |

The key trick is **Montgomery batch inversion**: each GPU thread handles a group of keys
and spends **one** modular inverse (the most expensive operation) on the whole group
instead of one per key.

**Get your AMD card mining (fast):**

```
# 1) You need the AMD GPU driver (it ships the OpenCL runtime) and Python 3.
# 2) Install the Python <-> GPU bridge (prebuilt wheel, no compiler needed):
pip install pyopencl numpy

# 3) Prove it works end-to-end (finds the already-known key of Puzzle #70 on your GPU):
python gpu/miner_gpu.py --teste

# 4) Measure your card's speed:
python gpu/miner_gpu.py --bench

# 5) Mine the #71 pool on the GPU (band 28-29, 3 modes, submits to the server):
python gpu/miner_gpu_pool.py
```

Want more speed? Raise `GRP` (8 → 16 → 32 → 64) in **both** `gpu/secp256k1.cl` (the
`#define GRP`) and `gpu/miner_gpu_pool.py`. Bigger `GRP` is faster but the **first** kernel
compile takes longer (it is cached afterwards). GRP=32 compiles in seconds and is a good
default. See [`gpu/README.md`](gpu/README.md) for the full design, the verification of
every stage, and notes on the AMD Polaris OpenCL compiler quirks we worked around.

> Same honest warning as above: even ~35 M keys/s is **nothing** against 1.18 × 10²¹ keys.
> Sweeping the whole #71 range at that rate would still take on the order of **a million
> years**. This is engineering practice and a fun challenge — **not** a way to get rich.
> Don't buy hardware expecting a return.

---

## 20 languages

The program is **English by default** and also speaks: Português, Español, 中文, 日本語,
Deutsch, Français, Русский, हिन्दी, العربية, বাংলা, Bahasa Indonesia, Italiano, 한국어,
Türkçe, Tiếng Việt, Polski, Українська, فارسی, ไทย. Use `--lang <code>`; without it, it
follows your operating system. Translations live in
[`minerador/lang/translations.json`](minerador/lang/translations.json) — pull requests to
improve them are welcome.

---

## Collaboration & transparency

- The space is split into **ranges**; each person tests ranges and logs them, so nobody
  repeats the same work. See [RANGES.md](RANGES.md) for the log format.
- **Individual keys are never published** (there are trillions). Only the **ranges**
  (start, end) are.
- No private key and no personal data of yours is ever collected or sent — only the
  numeric bounds of the ranges you swept. See [CONSENT.md](CONSENT.md).

### Submitting ranges to GitHub

Each copy of the program **cannot** hold a GitHub token (everyone would have it and could
wipe the repo). The ranges go to a small **central server you control**, and that server
is what writes to GitHub. With no server configured, ranges stay in your local
`tested_ranges.csv`, which you can submit as a Pull Request.

---

## Prize

**Whoever finds the key keeps the entire prize.** No splitting, no custody — so nobody has
to trust anyone with the key or the money.

## License

Code under the MIT License (or whichever you choose). The range log is public data.
