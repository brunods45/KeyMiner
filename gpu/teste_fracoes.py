#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Teste da ideia de SONDAS FRACIONARIAS (pontos estrategicos da faixa).

No puzzle #70 (ja resolvido, chave conhecida), roda sondas comecando em
posicoes percentuais da faixa [2^69, 2^70) e varre um PEDACO fixo em cada uma,
usando o MESMO kernel de busca do #71 (k_search_grp). Mede, de verdade:
  - a sonda alcanca a chave dentro do pedaco? (achou / nao achou)
  - quanto varreu e quantas chaves ainda faltariam ate a chave.

Assim da pra VER quanto de range e preciso em cada ponto pra achar a chave.

  python teste_fracoes.py
"""
import os, time
import numpy as np
import pyopencl as cl

GRP = 32
P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

NTH        = 1 << 15
STEPS      = 16
INIT_CHUNK = 8192
STRIDE     = NTH * GRP
PER_LAUNCH = NTH * GRP * STEPS

# ---- alvo: puzzle #70 (resolvido) ----
NUM  = 70
KEY  = 0x349b84b6431a6c4ef1
ADDR = "19YZECXj3SxEZMoUeJ1yiPsw8xANe7M7QR"
LO   = 1 << 69
HI   = 1 << 70
SPAN = HI - LO

CHUNK = 14_000_000_000     # 14 bilhoes de chaves por sonda (o que voce pediu)

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def _addr_h160(addr):
    n = 0
    for c in addr: n = n*58 + _B58.index(c)
    return n.to_bytes(25, "big")[1:21]

def _pack256(x): return np.array([(x >> (32*i)) & 0xFFFFFFFF for i in range(8)], dtype=np.uint32)
def _unpack256(a): return sum(int(a[i]) << (32*i) for i in range(8))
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

_dev = next(d for p in cl.get_platforms() for d in p.get_devices() if d.type & cl.device_type.GPU)
_ctx = cl.Context([_dev]); _q = cl.CommandQueue(_ctx)
_src = open(os.path.join(os.path.dirname(__file__), "secp256k1.cl")).read()
_prg = cl.Program(_ctx, _src).build()
_mf = cl.mem_flags
_k_init = cl.Kernel(_prg, "k_init"); _k_exp = cl.Kernel(_prg, "k_expand"); _k_grp = cl.Kernel(_prg, "k_search_grp")

_xD, _yD = _mul(NTH*GRP)
_D = np.empty(16, dtype=np.uint32); _D[:8]=_pack256(_xD); _D[8:]=_pack256(_yD)
_Dbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_D)
_Tbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_h160_words(_addr_h160(ADDR).hex()))

def _setup(start):
    IX = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    IY = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(start))
    for off in range(0, NTH, INIT_CHUNK):
        n = min(INIT_CHUNK, NTH - off)
        _k_init(_q,(n,),None, sb, np.uint32(GRP), IX, IY, global_offset=(off,)); _q.finish()
    for j in range(1, GRP):
        _k_exp(_q,(NTH,),None, IX, IY, np.uint32((j-1)*NTH), np.uint32(j*NTH)); _q.finish()
    return IX, IY

def sonda(label, start, chunk):
    found = np.zeros(1, np.uint32); fkey = np.zeros(8, np.uint32)
    fb = cl.Buffer(_ctx, _mf.READ_WRITE|_mf.COPY_HOST_PTR, hostbuf=found)
    kb = cl.Buffer(_ctx, _mf.WRITE_ONLY, fkey.nbytes)
    pct = (start - LO)/SPAN*100
    print(f"\n>> sonda {label}: comeca em {pct:.6f}% (chave em {(KEY-LO)/SPAN*100:.6f}%)")
    print(f"   start={start:x} | vou varrer {chunk:,} chaves")
    IX, IY = _setup(start); s = start; t0=time.time(); achou=0
    while True:
        sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(s))
        _k_grp(_q,(NTH,),None, IX, IY, np.uint32(STEPS), _Dbuf, sb, np.uint32(STRIDE), _Tbuf, fb, kb); _q.finish()
        cl.enqueue_copy(_q, found, fb); _q.finish(); achou=int(found[0])
        s += PER_LAUNCH; varrido = s - start
        taxa = varrido/max(time.time()-t0,1e-9)/1e6
        print(f"   varrido {varrido:,} | {taxa:5.1f} M/s", end="\r", flush=True)
        if achou:
            cl.enqueue_copy(_q, fkey, kb); _q.finish()
            print(f"\n   *** ACHOU a chave {(_unpack256(fkey)):x} nesta sonda! ***")
            return True, varrido
        if varrido >= chunk:
            dist = KEY - s
            print(f"\n   nao achou. varreu {varrido:,} chaves (ate {(s-LO)/SPAN*100:.9f}%).")
            if dist > 0:
                print(f"   a chave ainda esta {dist:,} chaves a frente "
                      f"(= {dist/chunk:,.0f} pedacos de {chunk/1e9:.0f} bi).")
            else:
                print(f"   a chave ficou {-dist:,} chaves ATRAS do fim desta sonda.")
            return False, varrido

def main():
    print("="*72)
    print(f"TESTE DE SONDAS FRACIONARIAS no puzzle #{NUM} (resolvido)")
    print(f"GPU: {_dev.name} | faixa [2^69,2^70) | chave em {(KEY-LO)/SPAN*100:.6f}%")
    print(f"pedaco por sonda: {CHUNK:,} chaves")
    print("="*72)
    res = []
    # controle: comeca 14 bi ANTES da chave -> tem que achar
    res.append(("controle (14 bi antes da chave)", sonda("controle", KEY - CHUNK, CHUNK)))
    # as sondas que voce pediu
    for p in [64.1, 64.2, 64.3]:
        start = LO + int(SPAN * p/100)
        res.append((f"{p:.2f}%", sonda(f"{p:.2f}%", start, CHUNK)))
    print("\n" + "="*72)
    print("RESUMO")
    for nome, (achou, varrido) in res:
        print(f"  {nome:<34} : {'ACHOU' if achou else 'nao achou'} ({varrido:,} chaves)")
    print("="*72)

if __name__ == "__main__":
    main()
