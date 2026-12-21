#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
puzzle71_torrent.py - Collaborative "torrent-style" search for Bitcoin Puzzle #71.

WHAT IT DOES
------------
- Sweeps blocks of keys and NEVER repeats an already-tested block (it stores the
  tested ranges and skips what is done - like a torrent that does not re-download
  pieces it already has).
- In POOL mode (the pool's pattern, band 28%-29%) it rotates through 3 phases, each
  runs ~1 billion keys and then hands over to the next:
     Phase 1 (base)   : keeps going bottom-up from where the pool stopped.
     Phase 2 (center) : starts at the middle of the band (28.5%) and opens down and up.
     Phase 3 (random) : picks a random spot in the band and runs there.
  Then it goes back to Phase 1 and repeats.
- In FREE mode you choose any region (e.g. 89-90%) and it sweeps there, skipping
  what was already tested.
- Every 2 hours it logs the ranges YOU tested (only the numeric bounds, no key and
  no personal data) - locally to a CSV and, if a central server is configured, to it.

HONESTY
-------
- This does NOT raise your odds of finding the key. Every position is equally
  unlikely; rotating phases only makes the pool cover the band more evenly. The
  practical chance stays ~zero. Run it for fun, not for profit.
- Whoever finds the key keeps the whole prize. No splitting, no custody: nobody
  has to "hand the key" to anyone.

LANGUAGES
---------
Default is English. Pick another with --lang (pt, es, zh, ja, de, fr, ru, hi, ar,
bn, id, it, ko, tr, vi, pl, uk, fa, th). Without --lang it follows your OS language
and falls back to English. Translations live in lang/translations.json (PRs welcome).

USAGE
-----
  python puzzle71_torrent.py                      -> pool mode (28-29), 3 phases, English
  python puzzle71_torrent.py --lang pt
  python puzzle71_torrent.py --modo livre --regiao 89-90
  python puzzle71_torrent.py --selftest           -> only the math self-test
  python puzzle71_torrent.py --verify             -> only the solved-puzzle check
  python puzzle71_torrent.py --reset              -> wipe the saved progress
  python puzzle71_torrent.py --demo               -> tiny quota, just to watch it rotate
"""

import sys, os, time, json, hashlib, random, argparse, locale
from multiprocessing import Process, Value, Queue, cpu_count

try:
    import winsound
except Exception:
    winsound = None

try:
    import urllib.request
except Exception:
    urllib = None

# ===========================================================================
# Internationalization (i18n)
# ===========================================================================
LANGDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lang")
_T = {}
_LANG = "en"

def load_lang(code):
    global _T, _LANG
    try:
        with open(os.path.join(LANGDIR, "translations.json"), encoding="utf-8") as f:
            allt = json.load(f)
    except Exception:
        allt = {}
    en = allt.get("en", {})
    if not code:
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")   # getdefaultlocale works best on Windows
                code = (locale.getdefaultlocale()[0] or "en").split("_")[0].lower()
        except Exception:
            code = "en"
    code = str(code).lower()
    if code not in allt:
        code = "en"
    _LANG = code
    _T = {**en, **allt.get(code, {})}      # per-key fallback to English

def L(key, **kw):
    s = _T.get(key) or key
    try:
        return s.format(**kw) if kw else s
    except Exception:
        return s

load_lang("en")   # safe default so L() works even before main()

# ===========================================================================
# secp256k1 curve
# ===========================================================================
P  = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
G  = (Gx, Gy)

# ===========================================================================
# Target and #71 space
# ===========================================================================
TARGET_ADDRESS = "1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU"
TARGET_H160    = bytes.fromhex("f6f5431d25bbf7b12e8add9af5e3475c44a0a5b8")

GLOBAL_LOW  = 1 << 70          # 2^70
GLOBAL_HIGH = (1 << 71) - 1    # 2^71 - 1
GSPAN       = GLOBAL_HIGH - GLOBAL_LOW + 1

BLOCK       = 1 << 18          # 262,144 keys per block
QUOTA_KEYS  = 1_000_000_000    # 1 billion keys per phase
SUBMIT_SECS = 2 * 3600         # log ranges every 2 hours

CHECKPOINT  = "keyminer.json"
LOG_CSV     = "tested_ranges.csv"

# Central server base URL. Defaults to the public KeyMiner server so the program
# syncs tested ranges out of the box; override with the PUZZLE71_SERVER env var,
# or set it to "" to work offline (CSV only).
# NEVER put a GitHub token in here: see the note at the bottom of the file.
DEFAULT_SERVER = "https://keyminer.netlify.app/api"
SERVER_URL  = os.environ.get("PUZZLE71_SERVER", DEFAULT_SERVER).strip().rstrip("/")
SUBMIT_URL  = (SERVER_URL + "/submit") if SERVER_URL else ""
RANGES_URL  = (SERVER_URL + "/ranges") if SERVER_URL else ""

DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

# ===========================================================================
# Point math (affine)
# ===========================================================================
def inv_mod(x, m=P):
    return pow(x, m - 2, m)

def point_add(p1, p2):
    if p1 is None: return p2
    if p2 is None: return p1
    x1, y1 = p1; x2, y2 = p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if x1 == x2 and y1 == y2:
        s = (3 * x1 * x1) * inv_mod(2 * y1) % P
    else:
        s = (y2 - y1) * inv_mod(x2 - x1) % P
    x3 = (s * s - x1 - x2) % P
    y3 = (s * (x1 - x3) - y1) % P
    return (x3, y3)

def scalar_mul(k, point=G):      # double-and-add, used once per block
    result = None; addend = point
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result

# ===========================================================================
# Key -> hash160 / address (compressed, which is the target's format)
# ===========================================================================
def h160_point(point):
    x, y = point
    pub = (b"\x02" if y % 2 == 0 else b"\x03") + x.to_bytes(32, "big")
    return hashlib.new("ripemd160", hashlib.sha256(pub).digest()).digest()

# ---------------------------------------------------------------------------
# Optional fast engine: libsecp256k1 (the same C library Bitcoin Core uses),
# via the 'coincurve' package. Produces identical results to the pure-Python
# path above; it is only ~10x faster. If coincurve is not installed, the miner
# transparently falls back to pure Python, so it still runs anywhere with no
# compiler. To enable the fast path: pip install coincurve
# ---------------------------------------------------------------------------
try:
    from coincurve import PublicKey as _CCPub
    _CC_G = _CCPub.from_valid_secret((1).to_bytes(32, "big"))
    HAVE_CC = True
except Exception:
    HAVE_CC = False

def _h160_bytes(pub):
    return hashlib.new("ripemd160", hashlib.sha256(pub).digest()).digest()

# ---------------------------------------------------------------------------
# Fastest engine: compiled C core (fast/kmcore.dll) with Montgomery batch
# inversion, ~14x over coincurve. Optional, built from fast/kmcore.c (verified
# bit-for-bit against the pure-Python path). Absent -> coincurve -> pure Python.
# ---------------------------------------------------------------------------
try:
    import ctypes as _ct
    _FAST_DLL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fast", "kmcore.dll")
    if os.path.exists(_FAST_DLL):
        _fastlib = _ct.CDLL(_FAST_DLL)
        _fastlib.scan_block2.restype = _ct.c_int
        _fastlib.scan_block2.argtypes = [_ct.c_char_p, _ct.c_uint64, _ct.c_char_p, _ct.POINTER(_ct.c_uint64)]
        HAVE_FAST = True
    else:
        HAVE_FAST = False
except Exception:
    HAVE_FAST = False

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def _addr(point):
    payload = b"\x00" + h160_point(point)
    chk = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    full = payload + chk
    n = int.from_bytes(full, "big"); out = ""
    while n > 0:
        n, r = divmod(n, 58); out = B58[r] + out
    for b in full:
        if b == 0: out = "1" + out
        else: break
    return out

# ===========================================================================
# Self-test (safety lock: if the math is wrong, do not search)
# ===========================================================================
def selftest():
    print(L("selftest"))
    a1 = _addr(scalar_mul(1)) == "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"
    a70 = _addr(scalar_mul(0x349b84b6431a6c4ef1)) == "19YZECXj3SxEZMoUeJ1yiPsw8xANe7M7QR"
    base = scalar_mul(GLOBAL_LOW); pt = base; inc = True
    for k in range(GLOBAL_LOW, GLOBAL_LOW + 40):
        if h160_point(pt) != h160_point(scalar_mul(k)):
            inc = False; break
        pt = point_add(pt, G)
    print(f"  key 1              : {'OK' if a1 else 'FAIL'}")
    print(f"  key #70            : {'OK' if a70 else 'FAIL'}")
    print(f"  incremental +G     : {'OK' if inc else 'FAIL'}")
    ok = a1 and a70 and inc
    print(L("ok") if ok else L("fail"))
    print()
    return ok

# ===========================================================================
# Verification against ALREADY-SOLVED puzzles (public keys + public addresses).
# Each pair below was confirmed to match using this very engine.
# ===========================================================================
KNOWN_SOLVED = [
    (1,  0x1,                  "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"),
    (5,  0x15,                 "1E6NuFjCi27W5zoXg8TRdcSRq84zJeBW3k"),
    (10, 0x202,                "1LeBZP5QCwwgXRtmVUvTVrraqPUokyLHqe"),
    (15, 0x68f3,               "1QCbW9HWnwQWiQqVo5exhAnmfqKRrCRsvW"),
    (20, 0xd2c55,              "1HsMJxNiV7TLxmoF6uJNkydxPFDog4NQum"),
    (25, 0x1fa5ee5,            "15JhYXn6Mx3oF4Y7PcTAv2wVVAuCFFQNiP"),
    (70, 0x349b84b6431a6c4ef1, "19YZECXj3SxEZMoUeJ1yiPsw8xANe7M7QR"),
]

def verify():
    print(L("verify_title"))
    bad = 0
    for n, k, addr in KNOWN_SOLVED:
        got = _addr(scalar_mul(k))
        in_range = (1 << (n - 1)) <= k < (1 << n)
        okk = (got == addr) and in_range
        if not okk:
            bad += 1
        print(f"  #{n:<3} key=0x{k:<18x} -> {got}  [{'OK' if okk else 'FAIL'}]")
    if bad == 0:
        print(L("verify_pass", n=len(KNOWN_SOLVED)))
        print()
        return True
    print(L("verify_fail", bad=bad, n=len(KNOWN_SOLVED)))
    print()
    return False

# ===========================================================================
# Alert when found
# ===========================================================================
def alerta(msg):
    for path in ("ACHEI.txt", os.path.join(DESKTOP, "FOUND_PUZZLE71.txt")):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(msg)
        except Exception:
            pass
    try:
        if winsound is not None:
            for _ in range(10):
                winsound.Beep(1200, 250); winsound.Beep(1800, 250)
    except Exception:
        pass

# ===========================================================================
# Region (exact percentages, no float so we keep precision at 2^70)
# ===========================================================================
def pct_to_key(pct_str):
    pct_str = pct_str.strip()
    if "." in pct_str:
        int_p, dec_p = pct_str.split(".", 1)
    else:
        int_p, dec_p = pct_str, ""
    num = int(int_p + dec_p)
    den = 100 * (10 ** len(dec_p))
    return GLOBAL_LOW + (GSPAN * num) // den

def region_blocks(regiao):
    lo_s, hi_s = regiao.split("-")
    lo_key = pct_to_key(lo_s)
    hi_key = pct_to_key(hi_s)
    lo_b = (lo_key - GLOBAL_LOW) // BLOCK
    hi_b = (hi_key - GLOBAL_LOW + BLOCK - 1) // BLOCK   # exclusive
    return lo_b, hi_b

def block_key_bounds(b):
    i0 = GLOBAL_LOW + b * BLOCK
    i1 = min(i0 + BLOCK, GLOBAL_HIGH + 1)
    return i0, i1

# ===========================================================================
# Tested ranges: list of [start, end) intervals in global block index
# ===========================================================================
def merge_intervals(ivs):
    ivs = sorted(ivs)
    out = []
    for s, e in ivs:
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out

def blocks_to_intervals(blocks):
    out = []
    for b in sorted(blocks):
        if out and b == out[-1][1]:
            out[-1][1] = b + 1
        else:
            out.append([b, b + 1])
    return out

def in_intervals(ivs, b):
    lo, hi = 0, len(ivs)
    while lo < hi:
        mid = (lo + hi) // 2
        s, e = ivs[mid]
        if b < s:   hi = mid
        elif b >= e: lo = mid + 1
        else:       return True
    return False

# ===========================================================================
# Worker: tests a full block incrementally
# ===========================================================================
def worker(in_q, out_q, found):
    STEP = 5000       # report partial progress this often (keys) -> smooth live display
    while True:
        item = in_q.get()
        if item is None:
            return
        idx = item
        i0, i1 = block_key_bounds(idx)
        if found.value:
            out_q.put(("d", idx, 0)); continue
        try:
            delta = 0
            if HAVE_FAST:
                # Fastest: compiled C core with Montgomery batch inversion.
                FAST_CHUNK = 25000
                k = i0
                fo = _ct.c_uint64(0)
                while k < i1:
                    if found.value:
                        break
                    n = i1 - k
                    if n > FAST_CHUNK:
                        n = FAST_CHUNK
                    if _fastlib.scan_block2(k.to_bytes(32, "big"), n, TARGET_H160, _ct.byref(fo)):
                        fk = k + fo.value
                        found.value = 1
                        msg = ("\n\n*** FOUND THE PUZZLE #71 KEY ***\n"
                               f"Key (hex)     : {format(fk, 'x')}\n"
                               f"Key (decimal) : {fk}\n"
                               f"Address       : {TARGET_ADDRESS}\n")
                        print(msg); alerta(msg)
                        break
                    k += n
                    out_q.put(("p", idx, n))
            elif HAVE_CC:
                # Fast path: libsecp256k1 point add in C, incremental +G.
                cur = _CCPub.from_valid_secret(i0.to_bytes(32, "big"))
                k = i0
                while k < i1:
                    if found.value:
                        break
                    if _h160_bytes(cur.format(compressed=True)) == TARGET_H160:
                        found.value = 1
                        msg = ("\n\n*** FOUND THE PUZZLE #71 KEY ***\n"
                               f"Key (hex)     : {format(k, 'x')}\n"
                               f"Key (decimal) : {k}\n"
                               f"Address       : {TARGET_ADDRESS}\n")
                        print(msg); alerta(msg)
                        break
                    cur = _CCPub.combine_keys([cur, _CC_G])
                    k += 1; delta += 1
                    if delta >= STEP:
                        out_q.put(("p", idx, delta)); delta = 0
            else:
                # Pure-Python fallback (no dependencies).
                pt = scalar_mul(i0)
                for k in range(i0, i1):
                    if found.value:
                        break
                    if h160_point(pt) == TARGET_H160:
                        found.value = 1
                        msg = ("\n\n*** FOUND THE PUZZLE #71 KEY ***\n"
                               f"Key (hex)     : {format(k, 'x')}\n"
                               f"Key (decimal) : {k}\n"
                               f"Address       : {TARGET_ADDRESS}\n")
                        print(msg); alerta(msg)
                        break
                    pt = point_add(pt, G)
                    delta += 1
                    if delta >= STEP:
                        out_q.put(("p", idx, delta)); delta = 0
            out_q.put(("d", idx, delta))
        except Exception:
            import traceback
            out_q.put(("e", idx, traceback.format_exc()))

# ===========================================================================
# State / checkpoint
# ===========================================================================
def default_state(modo, regiao):
    lo_b, hi_b = region_blocks(regiao)
    return {
        "versao": 2, "modo": modo, "regiao": regiao, "block": BLOCK,
        "fase": 1, "fase_chaves": 0, "ciclo": 0,
        "cursor_base": lo_b, "centro_step": 0, "p3_cursor": None,
        "chaves_testadas": 0, "faixas_testadas": [],
        "ultimo_envio": time.time(), "historico_enviado": False,
    }

def load_state(modo, regiao):
    if os.path.exists(CHECKPOINT):
        try:
            with open(CHECKPOINT, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("modo") == modo and d.get("regiao") == regiao and d.get("block") == BLOCK:
                return d
            print("Saved progress is for another config; starting fresh.\n")
        except Exception:
            pass
    return default_state(modo, regiao)

def save_state(st):
    tmp = CHECKPOINT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, CHECKPOINT)

# ===========================================================================
# Next block per phase
# ===========================================================================
def is_free(st, run_set, inflight, b):
    return (b not in run_set) and (b not in inflight) and (not in_intervals(st["faixas_testadas"], b))

def next_base(st, lo_b, hi_b, run_set, inflight):
    b = max(st["cursor_base"], lo_b)
    while b < hi_b:
        if is_free(st, run_set, inflight, b):
            st["cursor_base"] = b + 1
            return b
        b += 1
    st["cursor_base"] = hi_b
    return None

def next_centro(st, lo_b, hi_b, run_set, inflight):
    center = (lo_b + hi_b) // 2
    s = st["centro_step"]
    width = hi_b - lo_b
    while s <= 2 * width + 2:
        d = (s + 1) // 2
        b = center - d if (s % 2 == 1) else center + d
        if s == 0:
            b = center
        s += 1
        if lo_b <= b < hi_b and is_free(st, run_set, inflight, b):
            st["centro_step"] = s
            return b
    st["centro_step"] = s
    return None

def next_aleatorio(st, lo_b, hi_b, run_set, inflight):
    if hi_b - lo_b <= 0:
        return None
    for _ in range(64):
        if st["p3_cursor"] is None:
            st["p3_cursor"] = random.randrange(lo_b, hi_b)
        b = st["p3_cursor"]
        tent = 0
        while b < hi_b and tent < 4096:
            if is_free(st, run_set, inflight, b):
                st["p3_cursor"] = b + 1
                return b
            b += 1; tent += 1
        st["p3_cursor"] = None
    return None

FASES = {1: ("base", next_base), 2: ("center", next_centro), 3: ("random", next_aleatorio)}

def pick_block(st, lo_b, hi_b, run_set, inflight):
    return FASES[st["fase"]][1](st, lo_b, hi_b, run_set, inflight)

def phase_name(st):
    return {1: L("ph_base"), 2: L("ph_center"), 3: L("ph_random")}[st["fase"]]

# ===========================================================================
# Logging ranges (local CSV always; central server if configured)
# ===========================================================================
def enviar_intervalos(st, ivs):
    """Write intervals to the local CSV and (if configured) POST them to the server.
    ivs are [start_block, end_block) pairs in global block-index space."""
    if not ivs:
        return
    novo = not os.path.exists(LOG_CSV)
    try:
        with open(LOG_CSV, "a", encoding="utf-8") as f:
            if novo:
                f.write("start_hex,end_hex,keys,found,date,mode,region\n")
            for s, e in ivs:
                k0 = GLOBAL_LOW + s * BLOCK
                k1 = GLOBAL_LOW + e * BLOCK
                f.write(f"{k0:x},{k1:x},{(k1-k0)},no,"
                        f"{time.strftime('%Y-%m-%d')},{st['modo']},{st['regiao']}\n")
    except Exception as ex:
        print(f"  (warning: could not write local CSV: {ex})")
    if SUBMIT_URL and urllib is not None:
        # keys exceed 2^53, so send hex strings (JSON numbers would lose precision)
        payload = json.dumps({
            "puzzle": 71, "modo": st["modo"], "regiao": st["regiao"], "block": BLOCK,
            "faixas": [[format(GLOBAL_LOW + s*BLOCK, "x"), format(GLOBAL_LOW + e*BLOCK, "x")]
                       for s, e in ivs],
        }).encode("utf-8")
        try:
            req = urllib.request.Request(SUBMIT_URL, data=payload,
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=20).read()
            print(f"  ranges sent to the central server ({len(ivs)} interval(s)).")
        except Exception as ex:
            print(f"  (warning: server submit failed, kept only in local CSV: {ex})")

def registrar_faixas(st, pend_blocks):
    if not pend_blocks:
        return
    enviar_intervalos(st, blocks_to_intervals(pend_blocks))

def baixar_centrais(st):
    """Download the central list of already-tested ranges and merge it locally,
    so this machine skips blocks that anyone has already tested."""
    if not RANGES_URL or urllib is None:
        return None
    try:
        with urllib.request.urlopen(RANGES_URL, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as ex:
        print(f"  (warning: could not download the central list: {ex})")
        return None
    ivs = []
    for pair in data.get("faixas", []):
        try:
            k0 = int(str(pair[0]).replace("0x", ""), 16)
            k1 = int(str(pair[1]).replace("0x", ""), 16)
            s = (k0 - GLOBAL_LOW) // BLOCK
            e = (k1 - GLOBAL_LOW + BLOCK - 1) // BLOCK
            if e > s:
                ivs.append([s, e])
        except Exception:
            continue
    st["faixas_testadas"] = merge_intervals(st["faixas_testadas"] + ivs)
    print(f"  central list: {len(ivs)} range(s) merged "
          f"(now {len(st['faixas_testadas'])} known tested ranges).")
    return len(ivs)

# ===========================================================================
# Consent (shown once; only starts after acceptance)
# ===========================================================================
def consentimento():
    marca = ".consent_ok"
    if os.path.exists(marca):
        return True
    print("=" * 72)
    print(L("consent_title"))
    print("=" * 72)
    print(L("c1")); print(L("c2")); print(L("c3"))
    print("=" * 72)
    try:
        r = input(L("prompt")).strip().lower()
    except EOFError:
        r = ""
    if r in (L("accept").lower(), "accept", "yes", "y", "sim", "aceito"):
        try:
            open(marca, "w").close()
        except Exception:
            pass
        return True
    print(L("declined"))
    return False

# ===========================================================================
# Main
# ===========================================================================
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")   # so CJK/RTL text prints fine
    except Exception:
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default=None, help="en, pt, es, zh, ja, de, fr, ru, ...")
    ap.add_argument("--modo", choices=["pool", "livre"], default="pool")
    ap.add_argument("--regiao", default="28-29", help='e.g. "28-29" or "89-90"')
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()

    load_lang(args.lang)

    global QUOTA_KEYS
    if args.demo:
        QUOTA_KEYS = 2 * BLOCK

    if args.selftest:
        selftest(); return
    if args.verify:
        selftest(); verify(); return
    if args.reset and os.path.exists(CHECKPOINT):
        os.remove(CHECKPOINT); print("Progress wiped.")

    # trava de seguranca: matematica + 7 chaves ja resolvidas
    if not selftest():
        sys.exit(1)
    if not verify():
        sys.exit(1)
    if not args.demo and not consentimento():
        return

    regiao = "28-29" if args.modo == "pool" else args.regiao
    st = load_state(args.modo, regiao)
    lo_b, hi_b = region_blocks(regiao)

    # One-time: push ranges this machine tested BEFORE it had a server configured,
    # so your earlier work is counted too (not just blocks tested from now on).
    if SUBMIT_URL and not st.get("historico_enviado"):
        if st["faixas_testadas"]:
            print("  sending your previously-tested ranges to the central (one-time sync)...")
            enviar_intervalos(st, st["faixas_testadas"])
        st["historico_enviado"] = True
        save_state(st)

    # Pull the central list once at startup so we immediately skip tested blocks.
    if RANGES_URL:
        baixar_centrais(st); save_state(st)

    ncpu = max(1, cpu_count())
    print(f"{L('title')}")
    print(f"{L('target')}  : {TARGET_ADDRESS} (Puzzle #71)")
    print(f"{L('mode')}    : {args.modo}  region {regiao}  (blocks {lo_b:,} .. {hi_b:,})")
    if args.modo == "pool":
        print(f"Pattern : base -> center -> random, {QUOTA_KEYS:,} keys each")
    print(f"{L('cores')}   : {ncpu}   | resuming: phase {st['fase']}, cycle {st['ciclo']}, "
          f"tested {st['chaves_testadas']:,}")
    _eng = ("compiled C + batch inversion (fastest)" if HAVE_FAST
            else "libsecp256k1/coincurve (fast)" if HAVE_CC
            else "pure-python (slow; build fast/ or install coincurve)")
    print(f"Engine  : {_eng}")
    print(L("stop"))
    print()

    in_q, out_q = Queue(), Queue()
    found = Value("i", 0)
    procs = [Process(target=worker, args=(in_q, out_q, found)) for _ in range(ncpu)]
    for p in procs:
        p.start()

    run_set = set()
    pend_blocks = set()
    inflight = set()
    MAXQ = ncpu * 3

    last = st["chaves_testadas"]; last_print = 0; last_save = 0; last_time = 0
    cur_block = lo_b
    esgotado = False
    try:
        while found.value == 0:
            while len(inflight) < MAXQ:
                b = pick_block(st, lo_b, hi_b, run_set, inflight)
                if b is None:
                    if args.modo == "pool":
                        st["fase"] = 1 if st["fase"] == 3 else st["fase"] + 1
                        st["fase_chaves"] = 0
                        b2 = pick_block(st, lo_b, hi_b, run_set, inflight)
                        if b2 is None:
                            esgotado = True; break
                        b = b2
                    else:
                        esgotado = True; break
                inflight.add(b)
                in_q.put(b)
            if esgotado and not inflight:
                print("\n" + L("region_done"))
                break

            t_end = time.time() + 1.0
            got = False
            while time.time() < t_end:
                try:
                    msg = out_q.get(timeout=0.2)
                except Exception:
                    continue
                got = True
                kind = msg[0]
                if kind == "e":                       # a worker hit an error
                    inflight.discard(msg[1])
                    print(f"  (worker error on block {msg[1]}: {msg[2].strip().splitlines()[-1]})")
                    continue
                idx = msg[1]; n = msg[2]
                cur_block = idx
                st["chaves_testadas"] += n
                st["fase_chaves"] += n
                if kind == "d":                       # block finished
                    inflight.discard(idx)
                    run_set.add(idx); pend_blocks.add(idx)
                if args.modo == "pool" and st["fase_chaves"] >= QUOTA_KEYS:
                    nome = FASES[st["fase"]][0]
                    prox = 1 if st["fase"] == 3 else st["fase"] + 1
                    if st["fase"] == 3:
                        st["ciclo"] += 1
                    print(f"  >> phase '{nome}' did {st['fase_chaves']:,} keys; "
                          f"switching to phase {prox}.")
                    st["fase"] = prox; st["fase_chaves"] = 0
                    if prox == 3:
                        st["p3_cursor"] = None
                    break

            now = time.time()
            if now - last_print >= 1.0:
                tot = st["chaves_testadas"]
                dt = (now - last_time) if last_time else 1.0
                rate = (tot - last) / max(dt, 1e-9)
                last = tot; last_time = now; last_print = now
                band_keys = (hi_b - lo_b) * BLOCK
                pct = (tot / band_keys * 100) if band_keys else 0.0
                nm = phase_name(st) if args.modo == "pool" else "free"
                print(f"  {pct:.8f}%  |  block {cur_block - lo_b:,}  |  "
                      f"tested {tot:,}  |  {rate:,.0f} keys/s  |  phase {st['fase']}({nm}) cycle {st['ciclo']}",
                      flush=True)

            if now - last_save >= 5:
                if run_set:
                    st["faixas_testadas"] = merge_intervals(
                        st["faixas_testadas"] + blocks_to_intervals(run_set))
                    run_set.clear()
                save_state(st)
                last_save = now

            if now - st["ultimo_envio"] >= SUBMIT_SECS:
                registrar_faixas(st, pend_blocks)   # send what I tested
                pend_blocks.clear()
                baixar_centrais(st)                 # receive what everyone tested
                st["ultimo_envio"] = now
                save_state(st)

            if not got and not inflight:
                time.sleep(0.05)

    except KeyboardInterrupt:
        print("\nStopping... saving progress.")
    finally:
        found.value = 1
        for _ in procs:
            try: in_q.put(None)
            except Exception: pass
        for p in procs:
            p.join(timeout=3)
            if p.is_alive(): p.terminate()
        if run_set:
            st["faixas_testadas"] = merge_intervals(
                st["faixas_testadas"] + blocks_to_intervals(run_set))
            run_set.clear()
        registrar_faixas(st, pend_blocks)
        save_state(st)
        print(L("saved", t=f"{st['chaves_testadas']:,}", n=len(st["faixas_testadas"])))
        if found.value and os.path.exists("ACHEI.txt"):
            print(">>> Key found! See ACHEI.txt and FOUND_PUZZLE71.txt on your Desktop.")
        print(L("bye"))

# ===========================================================================
# SUBMITTING TO GITHUB (read this!)
# ---------------------------------------------------------------------------
# This program has NO (and must have no) GitHub token inside it: everyone who
# downloaded it would get that token and could delete/rewrite the repository.
# So it sends ranges to a CENTRAL SERVER (the PUZZLE71_SERVER env var, e.g.
# https://yourapi.com/ranges), and that server - which only you control - is what
# writes to GitHub (or a database). With no server set, ranges stay in the local
# tested_ranges.csv, which a participant can submit via Pull Request.
# ===========================================================================

if __name__ == "__main__":
    main()
