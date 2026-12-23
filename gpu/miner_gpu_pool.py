#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KeyMiner GPU - modo POOL (integrado ao sistema do #71).
Minera a faixa 28-29% na GPU (OpenCL) com inversao em lote, girando os 3 modos
do projeto - base / centro / aleatorio, 1 bilhao de chaves cada - e enviando as
faixas testadas pro servidor central (as mesmas da versao de CPU).

  python miner_gpu_pool.py            # minera (pool 28-29, 3 modos)
  python miner_gpu_pool.py --reset    # zera o checkpoint da GPU

Toda a matematica roda na placa; a CPU so orquestra.
"""
import os, json, time, random, argparse, urllib.request
import numpy as np
import pyopencl as cl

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
STEPS = 24                            # passos por lancamento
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
    _k_init(_q,(NTH,),None, sb, np.uint32(GRP), IX, IY); _q.finish()
    for j in range(1, GRP):
        _k_expand(_q,(NTH,),None, IX, IY, np.uint32((j-1)*NTH), np.uint32(j*NTH))
    _q.finish()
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
    return {"fase":0, "ciclo":0, "base_cur":LO_KEY, "centro_cur":CENTER,
            "chaves_testadas":0}

def save_state(st):
    tmp = CHECKPT + ".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(st,f)
    os.replace(tmp, CHECKPT)

# ===========================================================================
# loop principal
# ===========================================================================
FASES = ["base", "centro", "aleatorio"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    if args.reset and os.path.exists(CHECKPT):
        os.remove(CHECKPT); print("checkpoint da GPU zerado.")

    print("="*70)
    print("KeyMiner GPU - modo POOL (faixa 28-29, 3 modos, 1 bilhao cada)")
    print(f"GPU: {_dev.name} | {_dev.max_compute_units} CUs | GRP={GRP}")
    print(f"alvo #71: {TARGET71_H160}")
    print(f"banda 28-29: [{LO_KEY:x} .. {HI_KEY:x})")
    print("="*70)

    st = load_state()
    t0 = time.time(); base_total = st["chaves_testadas"]

    while True:
        fase = st["fase"]
        nome = FASES[fase]
        if nome == "base":
            inicio = st["base_cur"]
        elif nome == "centro":
            inicio = st["centro_cur"]
        else:
            inicio = random.randrange(LO_KEY, HI_KEY)
        inicio = max(LO_KEY, min(inicio, HI_KEY - QUOTA))

        print(f"\n>> modo '{nome}' (ciclo {st['ciclo']}): minerando "
              f"{QUOTA:,} chaves a partir de {inicio:x}")
        IX, IY = _setup(inicio)
        start = inicio; feito = 0; achou = 0
        while feito < QUOTA:
            achou = _launch(IX, IY, start)
            feito += PER_LAUNCH; start += PER_LAUNCH
            st["chaves_testadas"] += PER_LAUNCH
            el = time.time() - t0
            taxa = (st["chaves_testadas"] - base_total) / max(el,1e-9) / 1e6
            print(f"  modo {nome} ciclo {st['ciclo']} | "
                  f"{feito/QUOTA*100:5.1f}% do bilhao | total {st['chaves_testadas']:,} | "
                  f"{taxa:6.1f} M/s", end="\r", flush=True)
            if achou:
                key = _unpack256(_fkey)
                print(f"\n\n  *** ACHOU A CHAVE DO #71: {key:x} ***")
                open(os.path.join(os.path.dirname(__file__),"ACHOU_71.txt"),
                     "w").write(f"{key:x}\n")
                save_state(st); return
            save_state(st)
        # terminou o bilhao deste modo
        enviar([(inicio, inicio + QUOTA)])
        if nome == "base":   st["base_cur"]   = inicio + QUOTA
        if nome == "centro": st["centro_cur"] = inicio + QUOTA
        st["fase"] = (fase + 1) % 3
        if st["fase"] == 0: st["ciclo"] += 1
        save_state(st)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nparado. (progresso salvo no checkpoint)")
