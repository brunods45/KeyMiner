#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Estagio 2: verifica a aritmetica de campo (add/mul/inv) da GPU vs Python."""
import os, random
import numpy as np
import pyopencl as cl

P = (1 << 256) - (1 << 32) - 977

def pack(nums):
    arr = np.empty(len(nums) * 8, dtype=np.uint32)
    for j, x in enumerate(nums):
        for i in range(8):
            arr[j*8 + i] = (x >> (32*i)) & 0xFFFFFFFF
    return arr

def unpack(arr, j):
    x = 0
    for i in range(8):
        x |= int(arr[j*8 + i]) << (32*i)
    return x

# --- GPU ---
dev = next(d for p in cl.get_platforms() for d in p.get_devices()
           if d.type & cl.device_type.GPU)
ctx = cl.Context([dev])
q = cl.CommandQueue(ctx)
src = open(os.path.join(os.path.dirname(__file__), "secp256k1.cl")).read()
prg = cl.Program(ctx, src).build()
mf = cl.mem_flags

def run2(kernel, A, B):
    N = len(A)
    a = pack(A); b = pack(B); r = np.empty(N*8, dtype=np.uint32)
    ab = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=a)
    bb = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=b)
    rb = cl.Buffer(ctx, mf.WRITE_ONLY, r.nbytes)
    kernel(q, (N,), None, ab, bb, rb); cl.enqueue_copy(q, r, rb); q.finish()
    return [unpack(r, j) for j in range(N)]

def run1(kernel, A):
    N = len(A)
    a = pack(A); r = np.empty(N*8, dtype=np.uint32)
    ab = cl.Buffer(ctx, mf.READ_ONLY|mf.COPY_HOST_PTR, hostbuf=a)
    rb = cl.Buffer(ctx, mf.WRITE_ONLY, r.nbytes)
    kernel(q, (N,), None, ab, rb); cl.enqueue_copy(q, r, rb); q.finish()
    return [unpack(r, j) for j in range(N)]

random.seed(42)
N = 4096
A = [random.randrange(0, P) for _ in range(N)]
B = [random.randrange(0, P) for _ in range(N)]
# inclui casos de borda
A[0], B[0] = P-1, P-1
A[1], B[1] = 0, P-1
A[2], B[2] = 1, 1

print(f"Testando {N} casos em cada operacao...\n")

# --- add ---
got = run2(prg.k_fadd, A, B)
bad = sum(1 for j in range(N) if got[j] != (A[j]+B[j]) % P)
print(f"f_add : {'OK' if bad==0 else f'{bad} ERROS'}")

# --- mul ---
got = run2(prg.k_fmul, A, B)
bad = sum(1 for j in range(N) if got[j] != (A[j]*B[j]) % P)
print(f"f_mul : {'OK' if bad==0 else f'{bad} ERROS'}")
if bad:
    for j in range(N):
        if got[j] != (A[j]*B[j]) % P:
            print(f"  ex: a={A[j]:x}\n      b={B[j]:x}\n   got={got[j]:x}\n   exp={(A[j]*B[j])%P:x}")
            break

# --- inv ---
Ai = [x if x != 0 else 1 for x in A]
got = run1(prg.k_finv, Ai)
bad = sum(1 for j in range(N) if got[j] != pow(Ai[j], P-2, P))
print(f"f_inv : {'OK' if bad==0 else f'{bad} ERROS'}")
# checagem extra: a * a^-1 == 1
chk = all((Ai[j]*got[j]) % P == 1 for j in range(N))
print(f"a*inv==1 : {'OK' if chk else 'FALHOU'}")

print("\n>>> ESTAGIO 2 (campo) <<<", "CORRETO" if bad==0 else "FALHOU")
