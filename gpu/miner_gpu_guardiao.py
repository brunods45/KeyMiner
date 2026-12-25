#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Guardiao do KeyMiner GPU.

Mantem o miner_gpu_pool.py SEMPRE ligado. Se o minerador cair por qualquer
motivo (bug, reset de GPU/TDR do Windows, erro, a guarda anti-reset abortando),
o guardiao espera alguns segundos e religa sozinho. Assim voce pode sair e
voltar de madrugada que ele continua minerando.

Para de religar somente quando a chave for encontrada (arquivo ACHOU_71.txt)
ou quando voce aperta Ctrl-C.

  python miner_gpu_guardiao.py
"""
import os, sys, time, subprocess

AQUI  = os.path.dirname(os.path.abspath(__file__))
MINER = os.path.join(AQUI, "miner_gpu_pool.py")
ACHOU = os.path.join(AQUI, "ACHOU_71.txt")
RESOLVIDO = os.path.join(AQUI, "RESOLVIDO_71.txt")   # #71 resolvido por alguem na rede
ESPERA = 15   # segundos entre uma queda e o religamento

def log(msg):
    print(f"[guardiao {time.strftime('%H:%M:%S')}] {msg}", flush=True)

def main():
    log("no ar. Vou manter o KeyMiner GPU sempre ligado. Ctrl-C para parar de vez.")
    tentativa = 0
    while True:
        if os.path.exists(ACHOU):
            log(f"ACHOU_71.txt existe -> a chave foi encontrada! Nao vou religar.")
            log(f"veja o arquivo: {ACHOU}")
            return
        if os.path.exists(RESOLVIDO):
            log("RESOLVIDO_71.txt existe -> o #71 ja foi resolvido na rede. Nao vou religar.")
            return
        tentativa += 1
        log(f"ligando o minerador (tentativa #{tentativa})...")
        t0 = time.time()
        rc = subprocess.call([sys.executable, MINER])
        dur = (time.time() - t0) / 60.0
        if os.path.exists(ACHOU):
            log("a chave foi encontrada! guardiao encerrado.")
            return
        if os.path.exists(RESOLVIDO):
            log("o #71 ja foi resolvido na rede. guardiao encerrado (nao vou religar).")
            return
        log(f"o minerador saiu (codigo {rc}) depois de {dur:.1f} min. "
            f"religando em {ESPERA}s...")
        time.sleep(ESPERA)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[guardiao] encerrado por voce (Ctrl-C).")
