#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Estagio 3: verifica k*G na GPU vs referencia em Python puro."""
import os, random
import numpy as np
import pyopencl as cl

P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
N_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141

# --- referencia EC (Python puro) ---
def inv(a): return pow(a, P-2, P)
def padd(Pp, Qp):
    if Pp is None: return Qp
    if Qp is None: return Pp
    x1,y1 = Pp; x2,y2 = Qp
    if x1 == x2 and (y1 + y2) % P == 0: return None
    if Pp == Qp:
        lam = (3*x1*x1) * inv(2*y1) % P
    else:
        lam = (y2-y1) * inv((x2-x1) % P) % P
    x3 = (lam*lam - x1 - x2) % P
    y3 = (lam*(x1-x3) - y1) % P
    return (x3, y3)
def mul_ref(k):
    R = None; A = (Gx, Gy)
    while k:
        if k & 1: R = padd(R, A)
        A = padd(A, A); k >>= 1
    return R

def pack(nums):
    arr = np.empty(len(nums)*8, dtype=np.uint32)
    for j,x in enumerate(nums):
        for i in range(8): arr[j*8+i]=(x>>(32*i))&0xFFFFFFFF
    return arr
def unpack(arr,j):
    x=0
    for i in range(8): x|=int(arr[j*8+i])<<(32*i)
    return x

dev = next(d for p in cl.get_platforms() for d in p.get_devices()
           if d.type & cl.device_type.GPU)
ctx = cl.Context([dev]); q = cl.CommandQueue(ctx)
src = open(os.path.join(os.path.dirname(__file__), "secp256k1.cl")).read()
prg = cl.Program(ctx, src).build()
mf = cl.mem_flags

random.seed(7)
ks = [1, 2, 3, 0x15, 0x349b84b6431a6c4ef1]              # inclui a chave do #70
ks += [random.randrange(1<<70, 1<<71) for _ in range(27)]  # faixa do #71
N = len(ks)

k = pack(ks)
rx = np.empty(N*8, dtype=np.uint32); ry = np.empty(N*8, dtype=np.uint32)
kb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=k)
rxb = cl.Buffer(ctx, mf.WRITE_ONLY, rx.nbytes)
ryb = cl.Buffer(ctx, mf.WRITE_ONLY, ry.nbytes)
prg.k_scalar(q, (N,), None, kb, rxb, ryb)
cl.enqueue_copy(q, rx, rxb); cl.enqueue_copy(q, ry, ryb); q.finish()

bad = 0
for j,kk in enumerate(ks):
    gx, gy = unpack(rx,j), unpack(ry,j)
    ex, ey = mul_ref(kk)
    if (gx,gy) != (ex,ey):
        bad += 1
        if bad <= 2:
            print(f"  ERRO k={kk:x}\n   gpu x={gx:x}\n   ref x={ex:x}")

print(f"Testados {N} escalares (inclui #70 e aleatorios 2^70..2^71).")
print(f"1*G == G : {'OK' if unpack(rx,0)==Gx and unpack(ry,0)==Gy else 'FALHOU'}")
print(f"\n>>> ESTAGIO 3 (curva k*G) <<<", "CORRETO" if bad==0 else f"{bad} ERROS")
