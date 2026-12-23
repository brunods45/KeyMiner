#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KeyMiner GPU  -  minerador secp256k1 100% na GPU (OpenCL), com INVERSAO EM LOTE.
Cada thread cuida de GRP=8 chaves e gasta UM inverso modular por passo para o
grupo todo (truque de Montgomery). Toda a matematica roda na placa.

  python miner_gpu.py --teste    # acha a chave conhecida do #70 (prova)
  python miner_gpu.py --bench    # mede a velocidade (keys/s)
  python miner_gpu.py            # minera a faixa do #71 (demonstracao)
"""
import os, time, argparse
import numpy as np
import pyopencl as cl

GRP = 32  # tem que bater com o #define GRP do secp256k1.cl
TARGET71_H160 = "f6f5431d25bbf7b12e8add9af5e3475c44a0a5b8"
KEY70   = 0x349b84b6431a6c4ef1
H160_70 = "5db8cda53a6a002db10365967d7f85d19e171b10"

P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

# --- EC de referencia (Python) so para calcular o ponto-passo D = (NT*GRP)*G ---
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

def h160_words(hexstr):
    b=bytes.fromhex(hexstr)
    return np.array([int.from_bytes(b[i*4:i*4+4],"little") for i in range(5)],dtype=np.uint32)
def pack256(x):
    return np.array([(x>>(32*i))&0xFFFFFFFF for i in range(8)],dtype=np.uint32)
def unpack256(a):
    return sum(int(a[i])<<(32*i) for i in range(8))

# --- GPU ---
dev = next(d for p in cl.get_platforms() for d in p.get_devices()
           if d.type & cl.device_type.GPU)
ctx = cl.Context([dev]); q = cl.CommandQueue(ctx)
src = open(os.path.join(os.path.dirname(__file__),"secp256k1.cl")).read()
prg = cl.Program(ctx, src).build()
mf = cl.mem_flags
k_init = cl.Kernel(prg,"k_init")
k_expand = cl.Kernel(prg,"k_expand")
k_grp = cl.Kernel(prg,"k_search_grp")

def setup(nth, start):
    """Calcula os GRP pontos iniciais de cada thread e devolve os buffers."""
    IX = cl.Buffer(ctx, mf.READ_WRITE, nth*GRP*8*4)
    IY = cl.Buffer(ctx, mf.READ_WRITE, nth*GRP*8*4)
    START = pack256(start)
    sb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=START)
    # bloco j=0: (start + gid*GRP)*G
    k_init(q,(nth,),None, sb, np.uint32(GRP), IX, IY); q.finish()
    # blocos j=1..GRP-1: cada ponto = anterior + G
    for j in range(1, GRP):
        k_expand(q,(nth,),None, IX, IY, np.uint32((j-1)*nth), np.uint32(j*nth))
    q.finish()
    return IX, IY

def make_D(nth):
    xD, yD = _mul(nth*GRP)             # ponto-passo = (NT*GRP)*G
    D = np.empty(16, dtype=np.uint32)
    D[:8]  = pack256(xD); D[8:] = pack256(yD)
    return cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=D)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teste", action="store_true")
    ap.add_argument("--bench", action="store_true")
    args = ap.parse_args()
    print(f"GPU: {dev.name} | {dev.max_compute_units} CUs | {dev.max_clock_frequency} MHz | GRP={GRP}\n")
    T = h160_words(TARGET71_H160)

    if args.teste:
        print("TESTE: procurando a chave do #70 (exercita a soma em lote)...")
        nth = 256; steps = 4
        stride = nth*GRP
        start = KEY70 - 1000 - stride          # #70 cai no passo s=1
        IX,IY = setup(nth, start); D = make_D(nth)
        sb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=pack256(start))
        tb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=h160_words(H160_70))
        found=np.zeros(1,np.uint32); fkey=np.zeros(8,np.uint32)
        fb=cl.Buffer(ctx,mf.READ_WRITE|mf.COPY_HOST_PTR,hostbuf=found)
        kb=cl.Buffer(ctx,mf.WRITE_ONLY,fkey.nbytes)
        k_grp(q,(nth,),None, IX,IY, np.uint32(steps), D, sb, np.uint32(stride), tb, fb, kb)
        q.finish(); cl.enqueue_copy(q,found,fb); cl.enqueue_copy(q,fkey,kb); q.finish()
        key=unpack256(fkey)
        if int(found[0]) and key==KEY70:
            print(f"  >>> ACHOU! chave = {key:x}  (== #70) — LOTE FUNCIONA <<<")
        else:
            print(f"  FALHOU: found={int(found[0])} key={key:x}")
        return

    if args.bench:
        print("BENCHMARK (modo lote, mediana de varias rodadas):\n")
        nth = 1<<15; steps = 12; stride = nth*GRP
        start = 1<<70
        t0=time.time(); IX,IY = setup(nth, start); D = make_D(nth)
        print(f"  setup: {time.time()-t0:.2f}s para {nth*GRP:,} pontos iniciais\n")
        sb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=pack256(start))
        tb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=T)
        found=np.zeros(1,np.uint32); fkey=np.zeros(8,np.uint32)
        fb=cl.Buffer(ctx,mf.READ_WRITE|mf.COPY_HOST_PTR,hostbuf=found)
        kb=cl.Buffer(ctx,mf.WRITE_ONLY,fkey.nbytes)
        k_grp(q,(nth,),None, IX,IY, np.uint32(steps), D, sb, np.uint32(stride), tb, fb, kb); q.finish()
        rates=[]
        for r in range(6):
            q.finish(); t0=time.time()
            k_grp(q,(nth,),None, IX,IY, np.uint32(steps), D, sb, np.uint32(stride), tb, fb, kb); q.finish()
            dt=time.time()-t0; tot=nth*GRP*steps; rate=tot/dt/1e6; rates.append(rate)
            print(f"  rodada {r+1}: {tot:,} chaves em {dt:5.3f}s = {rate:8.2f} M chaves/s")
        rates.sort()
        print(f"\n  >>> VELOCIDADE (mediana): {rates[len(rates)//2]:.2f} M chaves/s <<<")
        return

    print("Minerando a faixa do #71 em lote (Ctrl-C para parar)...")
    nth=1<<15; steps=64; stride=nth*GRP; per=nth*GRP*steps
    start=1<<70; IX,IY=setup(nth,start); D=make_D(nth)
    tb=cl.Buffer(ctx,mf.READ_ONLY|mf.COPY_HOST_PTR,hostbuf=T)
    found=np.zeros(1,np.uint32); fkey=np.zeros(8,np.uint32)
    fb=cl.Buffer(ctx,mf.READ_WRITE|mf.COPY_HOST_PTR,hostbuf=found)
    kb=cl.Buffer(ctx,mf.WRITE_ONLY,fkey.nbytes)
    done=0; t0=time.time(); cur_start=start
    try:
        while True:
            sb=cl.Buffer(ctx,mf.READ_ONLY|mf.COPY_HOST_PTR,hostbuf=pack256(cur_start))
            k_grp(q,(nth,),None, IX,IY, np.uint32(steps), D, sb, np.uint32(stride), tb, fb, kb); q.finish()
            cl.enqueue_copy(q,found,fb); q.finish()
            done+=per; cur_start+=per; el=time.time()-t0
            print(f"  testadas {done:,} | {done/el/1e6:.2f} M/s", end="\r", flush=True)
            if int(found[0]):
                cl.enqueue_copy(q,fkey,kb); q.finish()
                print(f"\n  >>> ACHOU A CHAVE DO #71: {unpack256(fkey):x} <<<")
                open("ACHOU_71.txt","w").write(f"{unpack256(fkey):x}\n"); break
    except KeyboardInterrupt:
        print("\n  parado.")

if __name__ == "__main__":
    main()
