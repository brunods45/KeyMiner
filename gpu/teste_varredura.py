#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Teste de VARREDURA do motor de busca da GPU.

Prova, de ponta a ponta, que o LACO DE BUSCA (o mesmo kernel k_search_grp que
roda no #71) de fato PEGA a chave quando a varredura passa por ela, TRAVA e
devolve a chave exata.

Para cada puzzle JA RESOLVIDO:
  - coloca o hash160 do ENDERECO PUBLICO daquele puzzle como alvo;
  - comeca a varredura ate 1 BILHAO de chaves ANTES da chave real (quando cabe);
  - varre pra frente, chave por chave, ate achar.
  - CONFIRMA: achou=1, a chave devolvida == chave real, e o hash160 bate.

Assim nao estamos testando so a funcao de hash: estamos provando que, ao
cruzar a chave certa no meio de um bilhao de chaves, o algoritmo "abre o
cadeado" e para.

  python teste_varredura.py

Usa o MESMO secp256k1.cl e os MESMOS parametros (NTH, GRP, STEPS) do minerador.
"""
import os, time
import numpy as np
import pyopencl as cl

GRP = 32   # tem que bater com o #define GRP do secp256k1.cl
P  = (1 << 256) - (1 << 32) - 977
Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

NTH        = 1 << 15                 # mesmos do minerador
STEPS      = 16
INIT_CHUNK = 8192
STRIDE     = NTH * GRP               # 1.048.576 chaves por bloco
PER_LAUNCH = NTH * GRP * STEPS       # ~16,7 M chaves por lancamento

ANTES = 1_000_000_000                # chaves varridas ANTES da chave real (quando cabe)

# puzzles JA RESOLVIDOS: (numero, chave, endereco publico)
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

# --- GPU ---
_dev = next(d for p in cl.get_platforms() for d in p.get_devices()
            if d.type & cl.device_type.GPU)
_ctx = cl.Context([_dev]); _q = cl.CommandQueue(_ctx)
_src = open(os.path.join(os.path.dirname(__file__), "secp256k1.cl")).read()
_prg = cl.Program(_ctx, _src).build()
_mf = cl.mem_flags
_k_init = cl.Kernel(_prg, "k_init")
_k_exp  = cl.Kernel(_prg, "k_expand")
_k_grp  = cl.Kernel(_prg, "k_search_grp")

# ponto-passo D = (NTH*GRP)*G
_xD, _yD = _mul(NTH*GRP)
_D = np.empty(16, dtype=np.uint32); _D[:8]=_pack256(_xD); _D[8:]=_pack256(_yD)
_Dbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_D)

def _setup(start):
    IX = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    IY = cl.Buffer(_ctx, _mf.READ_WRITE, NTH*GRP*8*4)
    sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(start))
    for off in range(0, NTH, INIT_CHUNK):
        n = min(INIT_CHUNK, NTH - off)
        _k_init(_q, (n,), None, sb, np.uint32(GRP), IX, IY, global_offset=(off,)); _q.finish()
    for j in range(1, GRP):
        _k_exp(_q,(NTH,),None, IX, IY, np.uint32((j-1)*NTH), np.uint32(j*NTH)); _q.finish()
    return IX, IY

def testar(num, key, addr):
    alvo_hex = _addr_h160(addr).hex()
    Tbuf = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_h160_words(alvo_hex))
    found = np.zeros(1, np.uint32); fkey = np.zeros(8, np.uint32)
    fb = cl.Buffer(_ctx, _mf.READ_WRITE|_mf.COPY_HOST_PTR, hostbuf=found)
    kb = cl.Buffer(_ctx, _mf.WRITE_ONLY, fkey.nbytes)

    antes = min(ANTES, key - 1)              # nao da pra varrer antes da chave 1
    start0 = key - antes
    teto   = antes + 2*PER_LAUNCH            # ja devia ter achado bem antes disso

    print(f"\npuzzle #{num}")
    print(f"  endereco publico : {addr}")
    print(f"  alvo hash160     : {alvo_hex}")
    print(f"  chave real       : {key:x}")
    print(f"  comeca em        : {start0:x}  ({antes:,} chaves ANTES da chave real)")

    IX, IY = _setup(start0)
    start = start0; t0 = time.time(); achou = 0
    while True:
        sb = cl.Buffer(_ctx, _mf.READ_ONLY|_mf.COPY_HOST_PTR, hostbuf=_pack256(start))
        _k_grp(_q,(NTH,),None, IX, IY, np.uint32(STEPS), _Dbuf, sb,
               np.uint32(STRIDE), Tbuf, fb, kb); _q.finish()
        cl.enqueue_copy(_q, found, fb); _q.finish()
        achou = int(found[0])
        start += PER_LAUNCH
        varrido = start - start0
        taxa = varrido / max(time.time()-t0, 1e-9) / 1e6
        print(f"  varrendo... {varrido:,} chaves | {taxa:6.1f} M/s", end="\r", flush=True)
        if achou:
            cl.enqueue_copy(_q, fkey, kb); _q.finish()
            break
        if varrido > teto:
            break

    if not achou:
        print(f"\n  *** FALHOU: varreu {start-start0:,} chaves (passou pela chave real "
              f"{key:x}) e NAO travou. ***")
        return False

    achada = _unpack256(fkey)
    ok_chave = (achada == key)
    print(f"\n  >>> TRAVOU! chave devolvida: {achada:x}")
    print(f"  chave devolvida == chave real ? {'SIM' if ok_chave else 'NAO (!!)'}")
    if not ok_chave:
        print(f"  *** FALHOU: devolveu a chave errada. ***")
        return False
    print(f"  OK: o laco cruzou ~{antes:,} chaves, reconheceu a chave e abriu o cadeado do #{num}.")
    return True

def main():
    print("="*70)
    print("TESTE DE VARREDURA - o motor pega a chave ao passar por ela?")
    print(f"GPU: {_dev.name} | {_dev.max_compute_units} CUs | GRP={GRP} | STEPS={STEPS}")
    print(f"kernel de busca: k_search_grp (o MESMO que minera o #71)")
    print(f"meta: varrer ate {ANTES:,} chaves antes de cada chave real e travar nela")
    print("="*70)
    resultados = []
    t0 = time.time()
    for num, key, addr in SOLVED:
        resultados.append((num, testar(num, key, addr)))
    print("\n" + "="*70)
    print("RESUMO")
    for num, ok in resultados:
        print(f"  puzzle #{num:<2} : {'PASSOU' if ok else 'FALHOU'}")
    todos = all(ok for _, ok in resultados)
    print("-"*70)
    print(f"  {'TODOS PASSARAM' if todos else 'HOUVE FALHA'}  "
          f"(tempo total {time.time()-t0:.0f}s)")
    print("="*70)

if __name__ == "__main__":
    main()
