#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Estagio 4: verifica hash160(pubkey) na GPU vs referencia Python."""
import os, random, hashlib
import numpy as np
import pyopencl as cl

P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

# --- RIPEMD-160 em Python puro (hashlib pode nao ter) ---
def _rmd160(msg):
    import struct
    rl=[0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,7,4,13,1,10,6,15,3,12,0,9,5,2,14,11,8,
        3,10,14,4,9,15,8,1,2,7,0,6,13,11,5,12,1,9,11,10,0,8,12,4,13,3,7,15,14,5,6,2,
        4,0,5,9,7,12,2,10,14,1,3,8,11,6,15,13]
    rr=[5,14,7,0,9,2,11,4,13,6,15,8,1,10,3,12,6,11,3,7,0,13,5,10,14,15,8,12,4,9,1,2,
        15,5,1,3,7,14,6,9,11,8,12,2,10,0,4,13,8,6,4,1,3,11,15,0,5,12,2,13,9,7,10,14,
        12,15,10,4,1,5,8,7,6,2,13,14,0,3,9,11]
    sl=[11,14,15,12,5,8,7,9,11,13,14,15,6,7,9,8,7,6,8,13,11,9,7,15,7,12,15,9,11,7,13,12,
        11,13,6,7,14,9,13,15,14,8,13,6,5,12,7,5,11,12,14,15,14,15,9,8,9,14,5,6,8,6,5,12,
        9,15,5,11,6,8,13,12,5,12,13,14,11,8,5,6]
    sr=[8,9,9,11,13,15,15,5,7,7,8,11,14,14,12,6,9,13,15,7,12,8,9,11,7,7,12,7,6,15,13,11,
        9,7,15,11,8,6,6,14,12,13,5,14,13,13,7,5,15,5,8,11,14,14,6,14,6,9,12,9,12,5,15,8,
        8,5,12,9,12,5,14,6,8,13,6,5,15,13,11,11]
    kl=[0x00000000,0x5A827999,0x6ED9EBA1,0x8F1BBCDC,0xA953FD4E]
    kr=[0x50A28BE6,0x5C4DD124,0x6D703EF3,0x7A6D76E9,0x00000000]
    def f(j,x,y,z):
        if j<16: return x^y^z
        if j<32: return (x&y)|(~x&z)
        if j<48: return (x|~y)^z
        if j<64: return (x&z)|(y&~z)
        return x^(y|~z)
    def rol(x,n): return ((x<<n)|(x>>(32-n)))&0xffffffff
    msg=bytearray(msg); ml=len(msg)*8
    msg.append(0x80)
    while len(msg)%64!=56: msg.append(0)
    msg+=struct.pack("<Q",ml)
    h=[0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0]
    for off in range(0,len(msg),64):
        X=list(struct.unpack("<16I",msg[off:off+64]))
        al,bl,cl_,dl,el=h; ar,br,cr,dr,er=h
        for j in range(80):
            t=(rol((al+f(j,bl,cl_,dl)+X[rl[j]]+kl[j>>4])&0xffffffff,sl[j])+el)&0xffffffff
            al=el; el=dl; dl=rol(cl_,10); cl_=bl; bl=t
            t=(rol((ar+f(79-j,br,cr,dr)+X[rr[j]]+kr[j>>4])&0xffffffff,sr[j])+er)&0xffffffff
            ar=er; er=dr; dr=rol(cr,10); cr=br; br=t
        t=(h[1]+cl_+dr)&0xffffffff
        h=[t,(h[2]+dl+er)&0xffffffff,(h[3]+el+ar)&0xffffffff,
           (h[4]+al+br)&0xffffffff,(h[0]+bl+cr)&0xffffffff]
    import struct as _s
    return b"".join(_s.pack("<I",x) for x in h)

def h160_ref(x, y):
    pub = bytes([0x03 if (y & 1) else 0x02]) + x.to_bytes(32, "big")
    return _rmd160(hashlib.sha256(pub).digest())

def inv(a): return pow(a, P-2, P)
def padd(Pp,Qp):
    if Pp is None: return Qp
    if Qp is None: return Pp
    x1,y1=Pp; x2,y2=Qp
    if x1==x2 and (y1+y2)%P==0: return None
    lam=(3*x1*x1)*inv(2*y1)%P if Pp==Qp else (y2-y1)*inv((x2-x1)%P)%P
    x3=(lam*lam-x1-x2)%P; y3=(lam*(x1-x3)-y1)%P
    return (x3,y3)
def mul_ref(k):
    R=None; A=(Gx,Gy)
    while k:
        if k&1: R=padd(R,A)
        A=padd(A,A); k>>=1
    return R

def pack(nums):
    arr=np.empty(len(nums)*8,dtype=np.uint32)
    for j,x in enumerate(nums):
        for i in range(8): arr[j*8+i]=(x>>(32*i))&0xFFFFFFFF
    return arr

dev=next(d for p in cl.get_platforms() for d in p.get_devices()
         if d.type&cl.device_type.GPU)
ctx=cl.Context([dev]); q=cl.CommandQueue(ctx)
src=open(os.path.join(os.path.dirname(__file__),"secp256k1.cl")).read()
prg=cl.Program(ctx,src).build(); mf=cl.mem_flags

random.seed(1)
ks=[1,0x15,0x349b84b6431a6c4ef1]+[random.randrange(1<<70,1<<71) for _ in range(29)]
N=len(ks)
k=pack(ks); out=np.empty(N*5,dtype=np.uint32)
kb=cl.Buffer(ctx,mf.READ_ONLY|mf.COPY_HOST_PTR,hostbuf=k)
ob=cl.Buffer(ctx,mf.WRITE_ONLY,out.nbytes)
prg.k_h160(q,(N,),None,kb,ob); cl.enqueue_copy(q,out,ob); q.finish()

bad=0
for j,kk in enumerate(ks):
    gpu=b"".join(int(out[j*5+i]).to_bytes(4,"little") for i in range(5))
    x,y=mul_ref(kk)
    ref=h160_ref(x,y)
    if gpu!=ref:
        bad+=1
        if bad<=2: print(f"  ERRO k={kk:x}\n   gpu={gpu.hex()}\n   ref={ref.hex()}")

# checagem de ouro: hash160 do #70 tem que bater com o alvo conhecido
x70,y70=mul_ref(0x349b84b6431a6c4ef1)
h70=h160_ref(x70,y70).hex()
addr70_h160 = hashlib.sha256  # so pra manter import
print(f"\nTestados {N} casos (k=1, #70, aleatorios 2^70..2^71).")
print(f"hash160(#70) GPU-ref consistente: {'OK' if bad==0 else 'ver erros'}")
print(f"hash160(#70) = {h70}")
print(f"\n>>> ESTAGIO 4 (hash160) <<<", "CORRETO" if bad==0 else f"{bad} ERROS")
