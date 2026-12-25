#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KeyMiner GPU - modo POOL (integrado ao sistema do #71).
Minera a faixa 28-29% na GPU (OpenCL) com inversao em lote, em modo ALEATORIO:
fica 10 minutos em um ponto sorteado, depois pula para outro ponto, sempre
PULANDO o que ja foi testado (cruza com o servidor + CSV local), ate fechar a
faixa. Envia os trechos varridos pro servidor central (os mesmos da CPU).

  python miner_gpu_pool.py            # minera (pool 28-29, aleatorio, hops de 10 min)
  python miner_gpu_pool.py --reset    # zera o checkpoint da GPU

Toda a matematica roda na placa; a CPU so orquestra.
"""
import os, sys, json, time, random, argparse, urllib.request
import numpy as np
import pyopencl as cl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checar_rede

GRP = 32   # tem que bater com o #define GRP do secp256k1.cl

# --- parametros da secp256k1 / #71 ---
TARGET71_H160 = "f6f5431d25bbf7b12e8add9af5e3475c44a0a5b8"
P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

GLOBAL_LOW  = 1 << 70
GLOBAL_HIGH = (1 << 71) - 1
GSPAN       = GLOBAL_HIGH - GLOBAL_LOW + 1
QUOTA       = 1_000_000_000          # 1 bilhao de chaves por modo
REGIAO      = "28-29"

# servidor central (mesmo da versao de CPU); vazio = so local
SERVER   = os.environ.get("PUZZLE71_SERVER", "https://keyminer.netlify.app/api").rstrip("/")
SUBMIT   = (SERVER + "/submit") if SERVER else ""
CHECKPT  = os.path.join(os.path.dirname(__file__), "keyminer_gpu.json")
CSVLOG   = os.path.join(os.path.dirname(__file__), "gpu_tested_ranges.csv")

# --- tamanho de trabalho da GPU ---
NTH   = 1 << 15                       # threads
STEPS = 16                            # passos por lancamento (margem de TDR)
INIT_CHUNK = 8192                     # threads por lancamento do setup (< 2s, evita TDR)
STRIDE = NTH * GRP
PER_LAUNCH = NTH * GRP * STEPS        # chaves por lancamento (~25 M)

def pct_to_key(pct):
    return GLOBAL_LOW + (GSPAN * int(pct)) // 100
LO_KEY = pct_to_key(28)
HI_KEY = pct_to_key(29)
CENTER = (LO_KEY + HI_KEY) // 2

# ===========================================================================
# GPU
# ===========================================================================
_dev = next(d for p in cl.get_platforms() for d in p.get_devices()
            if d.type & cl.device_type.GPU)
_ctx = cl.Context([_dev]); _q = cl.CommandQueue(_ctx)
_src = open(os.path.join(os.path.dirname(__file__), "secp256k1.cl")).read()
_prg = cl.Program(_ctx, _src).build()
_mf = cl.mem_flags
_k_init   = cl.Kernel(_prg, "k_init")
_k_expand = cl.Kernel(_prg, "k_expand")
_k_grp    = cl.Kernel(_prg, "k_search_grp")
_k_h160   = cl.Kernel(_prg, "k_h160")

# puzzles JA RESOLVIDOS (chave -> endereco publico): o motor tem que reproduzir
SOLVED = [
    (1,  0x1,                  "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"),
    (5,  0x15,                 "1E6NuFjCi27W5zoXg8TRdcSRq84zJeBW3k"),
    (10, 0x202,                "1LeBZP5QCwwgXRtmVUvTVrraqPUokyLHqe"),
    (15, 0x68f3,               "1QCbW9HWnwQWiQqVo5exhAnmfqKRrCRsvW"),
    (20, 0xd2c55,              "1HsMJxNiV7TLxmoF6uJNkydxPFDog4NQum"),
    (25, 0x1fa5ee5,            "15JhYXn6Mx3oF4Y7PcTAv2wVVAuCFFQNiP"),
    (70, 0x349b84b6431a6c4ef1, "19YZECXj3SxEZMoUeJ1yiPsw8xANe7M7QR"),
]
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def _addr_h160(addr):
    n = 0
    for c in addr: n = n*58 + _B58.index(c)
    return n.to_bytes(25, "big")[1:21]        # versao(1) + hash160(20) + checksum(4)

def _pack256(x):
    return np.array([(x >> (32*i)) & 0xFFFFFFFF for i in range(8)], dtype=np.uint32)
def _unpack256(a):
    return sum(int(a[i]) << (32*i) for i in range(8))
def _h160_words(h):
    b = bytes.fromhex(h)
    return np.array([int.from_bytes(b[i*4:i*4+4], "little") for i in range(5)], dtype=np.uint32)

def _inv(a): return pow(a, P-2, P)
def _padd(A, B):
    if A is None: return B
    if B is None: return A
    x1,y1=A; x2,y2=B
    if x1==x2 and (y1+y2)%P==0: return None
    lam=(3*x1*x1)*_inv(2*y1)%P if A==B else (y2-y1)*_inv((x2-x1)%P)%P
    x3=(lam*lam-x1-x2)%P; return (x3,(lam*(x1-x3)-y1)%P)
def _mul(k):
    R=None; Q=(Gx,Gy)
    while k:
        if k&1: R=_padd(R,Q)
        Q=_padd(Q,Q); k>>=1
    return R

# ponto-passo D = (NTH*GRP)*G, fixo
_xD, _yD = _mul(NTH*GRP)
_D = np.empty(16, dtype=np.uint32); _D[:8]=_pack256(_xD); _D[8:]=_pack256(_yD)
_Dbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_D)
_Tbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_h160_words(TARGET71_H160))

def _setup(start):
    IX = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    IY = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(start))
    # k_init em pedacos (< 2s cada) para nao estourar o watchdog (TDR) do Windows
    for off in range(0, NTH, INIT_CHUNK):
        n = min(INIT_CHUNK, NTH - off)
        _k_init(_q, (n,), None, sb, np.uint32(GRP), IX, IY, global_offset=(off,)); _q.finish()
    for j in range(1, GRP):
        _k_expand(_q,(NTH,),None, IX, IY, np.uint32((j-1)*NTH), np.uint32(j*NTH)); _q.finish()
    return IX, IY

_found = np.zeros(1, np.uint32); _fkey = np.zeros(8, np.uint32)
_fb = cl.Buffer(_ctx, _mf.READ_WRITE|_mf.COPY_HOST_PTR, hostbuf=_found)
_kb = cl.Buffer(_ctx, _mf.WRITE_ONLY, _fkey.nbytes)

def _launch(IX, IY, start):
    sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(start))
    _k_grp(_q,(NTH,),None, IX, IY, np.uint32(STEPS), _Dbuf, sb, np.uint32(STRIDE),
           _Tbuf, _fb, _kb); _q.finish()
    cl.enqueue_copy(_q, _found, _fb); _q.finish()
    return int(_found[0])

# ===========================================================================
# servidor + checkpoint
# ===========================================================================
def enviar(intervalos):
    """intervalos: lista de (start_key, end_key). Grava CSV e manda pro servidor."""
    if not intervalos: return
    novo = not os.path.exists(CSVLOG)
    try:
        with open(CSVLOG, "a", encoding="utf-8") as f:
            if novo: f.write("start_hex,end_hex,keys,found,date,mode,region\n")
            for s,e in intervalos:
                f.write(f"{s:x},{e:x},{e-s},no,{time.strftime('%Y-%m-%d')},gpu,{REGIAO}\n")
    except OSError: pass
    if SUBMIT:
        payload = json.dumps({"puzzle":71,"modo":"gpu","regiao":REGIAO,"block":1<<18,
                              "faixas":[[format(s,"x"),format(e,"x")] for s,e in intervalos]
                             }).encode("utf-8")
        try:
            req = urllib.request.Request(SUBMIT, data=payload,
                                         headers={"Content-Type":"application/json"})
            urllib.request.urlopen(req, timeout=20).read()
            print(f"  faixas enviadas ao servidor ({len(intervalos)}).            ")
        except Exception as ex:
            print(f"  (aviso: envio ao servidor falhou, fica no CSV local: {ex})")

def load_state():
    if os.path.exists(CHECKPT):
        try:
            with open(CHECKPT, encoding="utf-8") as f: return json.load(f)
        except Exception: pass
    return {"ciclo":0, "chaves_testadas":0, "ponto_atual":0}

def save_state(st):
    tmp = CHECKPT + ".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(st,f)
    os.replace(tmp, CHECKPT)

# ===========================================================================
# loop principal
# ===========================================================================
HOP_SECONDS = 600                 # 10 minutos em cada ponto aleatorio
CHUNK_EST   = 40_000_000_000      # folga p/ nao comecar um hop colado numa faixa testada

def _parse_pairs_band(pairs):
    """[["hex","hex"],...] -> [(s,e),...] recortado na banda 28-29."""
    out = []
    for p in pairs or []:
        try:
            s = int(str(p[0]).replace("0x", ""), 16)
            e = int(str(p[1]).replace("0x", ""), 16)
        except (ValueError, IndexError):
            continue
        s = max(s, LO_KEY); e = min(e, HI_KEY)
        if s < e: out.append((s, e))
    return out

def _merge(iv):
    iv = sorted(iv)
    out = []
    for s, e in iv:
        if out and s <= out[-1][1]:
            if e > out[-1][1]: out[-1][1] = e
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]

def fetch_tested():
    """Faixas ja testadas (servidor + CSV local), unidas e recortadas na banda."""
    cov = []
    if SERVER:
        try:
            with urllib.request.urlopen(SERVER + "/ranges", timeout=20) as r:
                j = json.loads(r.read().decode("utf-8"))
            cov += _parse_pairs_band(j.get("faixas", []))
        except Exception as ex:
            print(f"  (aviso: nao li as faixas do servidor: {ex})")
    if os.path.exists(CSVLOG):
        try:
            with open(CSVLOG, encoding="utf-8") as f:
                next(f, None)
                rows = [ln.split(",")[:2] for ln in f if "," in ln]
            cov += _parse_pairs_band(rows)
        except Exception:
            pass
    return _merge(cov)

def _overlaps(a, b, cov):
    for s, e in cov:
        if a < e and s < b: return True
        if s >= b: break
    return False

def pick_random_start(cov):
    """Ponto aleatorio na banda cujo trecho de ~1 hop nao cai em area ja testada."""
    hi = HI_KEY - CHUNK_EST
    if hi <= LO_KEY: return None
    for _ in range(20000):
        x = random.randrange(LO_KEY, hi)
        if not _overlaps(x, x + CHUNK_EST, cov):
            return x
    return None

def verificar_motor():
    """Reproduz na GPU os puzzles ja resolvidos (chave -> endereco)."""
    keys = [k for (_, k, _) in SOLVED]
    K = np.empty(len(keys)*8, dtype=np.uint32)
    for j, k in enumerate(keys): K[j*8:j*8+8] = _pack256(k)
    kb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=K)
    out = np.empty(len(keys)*5, dtype=np.uint32)
    ob = cl.Buffer(_ctx, _mf.WRITE_ONLY, out.nbytes)
    _k_h160(_q, (len(keys),), None, kb, ob)
    cl.enqueue_copy(_q, out, ob); _q.finish()
    ok = True
    for j, (num, k, addr) in enumerate(SOLVED):
        gpu = b"".join(int(out[j*5+i]).to_bytes(4, "little") for i in range(5))
        bom = (gpu == _addr_h160(addr))
        print(f"  puzzle #{num:<2} {addr} : {'OK' if bom else 'FALHOU'}")
        ok = ok and bom
    return ok

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    if args.reset and os.path.exists(CHECKPT):
        os.remove(CHECKPT); print("checkpoint da GPU zerado.")

    print("="*70)
    print("KeyMiner GPU - modo POOL (faixa 28-29, ALEATORIO, hops de 10 min)")
    print(f"GPU: {_dev.name} | {_dev.max_compute_units} CUs | GRP={GRP}")
    print(f"alvo #71: {TARGET71_H160}")
    print(f"banda 28-29: [{LO_KEY:x} .. {HI_KEY:x})")
    print("="*70)

    # antes de qualquer teste/mineracao: o #71 ja foi resolvido na rede?
    if checar_rede.bloquear_se_resolvido():
        try:
            open(os.path.join(os.path.dirname(__file__), "RESOLVIDO_71.txt"),
                 "w", encoding="utf-8").write("puzzle 71 resolvido (moedas movidas)\n")
        except OSError:
            pass
        return

    print("\nMotor: reproduzindo puzzles ja resolvidos na GPU...")
    if not verificar_motor():
        print("\n*** MOTOR FALHOU na verificacao — NAO vou minerar. ***")
        return
    print(">>> Motor verificado (7 puzzles resolvidos reproduzidos na GPU) <<<")

    st = load_state()
    t0 = time.time(); base_total = st["chaves_testadas"]

    cov = fetch_tested()
    largura = HI_KEY - LO_KEY
    testado = sum(e - s for s, e in cov)
    print(f"\nbanda 28-29: ~{largura:,} chaves | ja testadas (pool): ~{testado:,} "
          f"({testado/largura*100:.6f}%)")
    print(f"modo: ALEATORIO - {HOP_SECONDS//60} min em cada ponto, pulando o que ja foi "
          f"testado, ate fechar a faixa\n")
    ultima_sync = time.time()

    while True:
        inicio = pick_random_start(cov)
        if inicio is None:
            print("\n>>> Nao ha mais trechos nao testados na banda 28-29: faixa fechada. <<<")
            return
        st["ponto_atual"] = inicio; save_state(st)
        print(f"\n>> ponto aleatorio {inicio:x} (hop {st['ciclo']}): "
              f"minerando por {HOP_SECONDS//60} min")
        IX, IY = _setup(inicio)
        start = inicio; faults = 0; achou = 0; hop_t0 = time.time()
        while time.time() - hop_t0 < HOP_SECONDS:
            t_l = time.time()
            achou = _launch(IX, IY, start)
            dt_l = time.time() - t_l
            # lancamento real ~0,5-1 s. Rapido demais = GPU resetada (TDR) sem
            # processar: NAO conta, registra so o que varreu de verdade e sai.
            if dt_l < 0.15:
                faults += 1
                if faults >= 3:
                    print("\n\n*** GPU parou de processar (provavel reset/TDR do Windows). "
                          "Abortando para NAO contar chaves nao testadas. ***")
                    if start > inicio: enviar([(inicio, start)])
                    save_state(st); return
                continue
            faults = 0
            start += PER_LAUNCH
            st["chaves_testadas"] += PER_LAUNCH
            el = time.time() - t0
            taxa = (st["chaves_testadas"] - base_total) / max(el,1e-9) / 1e6
            resta = HOP_SECONDS - (time.time() - hop_t0)
            print(f"  ponto {inicio:x} | faltam {resta:4.0f}s | trecho {start-inicio:,} | "
                  f"total {st['chaves_testadas']:,} | {taxa:6.1f} M/s", end="\r", flush=True)
            if achou:
                key = _unpack256(_fkey)
                print(f"\n\n  *** ACHOU A CHAVE DO #71: {key:x} ***")
                open(os.path.join(os.path.dirname(__file__),"ACHOU_71.txt"),
                     "w").write(f"{key:x}\n")
                enviar([(inicio, start)]); save_state(st); return
            save_state(st)
        # fim dos 10 min -> registra o trecho varrido (de verdade) e pula p/ outro ponto
        enviar([(inicio, start)])
        cov = _merge(cov + [(inicio, start)])
        st["ciclo"] += 1; save_state(st)
        # a cada 30 min, re-sincroniza com o servidor (trechos de outros participantes)
        if time.time() - ultima_sync > 1800:
            cov = _merge(cov + fetch_tested()); ultima_sync = time.time()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nparado. (progresso salvo no checkpoint)")
