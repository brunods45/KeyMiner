#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
monitor_carteira.py  -  Vigia a carteira do Puzzle #71.

Checa de tempos em tempos, em APIs publicas de blockchain, se o endereco do
#71 ainda esta com os fundos parados. Se alguem "abrir a carteira" (gastar /
mover os fundos = o puzzle foi resolvido por alguem), o monitor ENCERRA o
minerador automaticamente, porque nao faz mais sentido gastar CPU.

- Nao precisa de biblioteca nenhuma (so a stdlib do Python).
- O endereco do #71 e publico e famoso; consultar o saldo dele nao expoe
  nenhum dado seu.

Uso:
    python monitor_carteira.py                 # checa a cada 3 min
    python monitor_carteira.py --intervalo 60  # checa a cada 60 s
    python monitor_carteira.py --so-checar      # faz 1 consulta e sai
"""

import sys
import json
import time
import argparse
import subprocess
import urllib.request
from datetime import datetime

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
TARGET_ADDRESS = "1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU"   # Puzzle #71
PROC_MARCAS    = ["puzzle71_torrent", "miner_gpu"]  # assinaturas: CPU e GPU
LOG_FILE       = "monitor_carteira.log"
UA             = "keyminer-monitor/1.0"

# APIs publicas (estilo Esplora). Tentadas em ordem ate uma responder.
APIS = [
    "https://mempool.space/api/address/{addr}",
    "https://blockstream.info/api/address/{addr}",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    linha = f"[{agora()}] {msg}"
    print(linha, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except OSError:
        pass


def consultar():
    """Retorna dict com saldo (satoshis), total recebido, total gasto e
    numero de transacoes. Lanca excecao se nenhuma API responder."""
    ultimo_erro = None
    for tpl in APIS:
        url = tpl.format(addr=TARGET_ADDRESS)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            cs = data.get("chain_stats", {})
            ms = data.get("mempool_stats", {})
            recebido = cs.get("funded_txo_sum", 0)
            gasto    = cs.get("spent_txo_sum", 0)
            txs      = cs.get("tx_count", 0)
            # transacao de saida pendente na mempool tambem conta como "abriu"
            gasto_mempool = ms.get("spent_txo_sum", 0)
            tx_mempool    = ms.get("tx_count", 0)
            return {
                "fonte": url.split("/")[2],
                "saldo": recebido - gasto,
                "recebido": recebido,
                "gasto": gasto,
                "txs": txs,
                "gasto_mempool": gasto_mempool,
                "tx_mempool": tx_mempool,
            }
        except Exception as e:   # noqa: BLE001
            ultimo_erro = e
            continue
    raise RuntimeError(f"nenhuma API respondeu ({ultimo_erro})")


def encerrar_minerador():
    """Encontra e encerra o processo do minerador no Windows."""
    log(">>> ENCERRANDO O MINERADOR <<<")
    cond = " -or ".join(f"$_.CommandLine -like '*{m}*'" for m in PROC_MARCAS)
    ps = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ {cond} }} | "
        "ForEach-Object { "
        "  Write-Output ('kill PID ' + $_.ProcessId); "
        "  Stop-Process -Id $_.ProcessId -Force "
        "}"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True, text=True, timeout=60,
        )
        if out.stdout.strip():
            log("powershell: " + out.stdout.strip().replace("\n", " | "))
        if out.returncode != 0 and out.stderr.strip():
            log("powershell stderr: " + out.stderr.strip().replace("\n", " | "))
        # deixa um aviso em arquivo, caso o minerador cheque uma flag de parada
        with open("PARAR.flag", "w", encoding="utf-8") as f:
            f.write(f"carteira aberta em {agora()} - minerador encerrado pelo monitor\n")
    except Exception as e:   # noqa: BLE001
        log(f"ERRO ao encerrar o minerador: {e}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Monitor da carteira do Puzzle #71")
    ap.add_argument("--intervalo", type=int, default=180,
                    help="segundos entre checagens (padrao 180)")
    ap.add_argument("--so-checar", action="store_true",
                    help="faz uma unica consulta e sai")
    args = ap.parse_args()

    log("=" * 64)
    log("MONITOR DA CARTEIRA DO PUZZLE #71")
    log(f"Endereco vigiado : {TARGET_ADDRESS}")
    log(f"Intervalo        : {args.intervalo}s")
    log("=" * 64)

    # --- linha de base ---
    try:
        base = consultar()
    except Exception as e:   # noqa: BLE001
        log(f"ERRO na primeira consulta: {e}")
        log("Tentarei de novo no proximo ciclo.")
        base = None

    if base:
        btc = base["saldo"] / 1e8
        log(f"Linha de base ({base['fonte']}): saldo {btc:.8f} BTC "
            f"| recebido {base['recebido']} sat | gasto {base['gasto']} sat "
            f"| {base['txs']} tx")
        if base["gasto"] > 0 or base["gasto_mempool"] > 0:
            log("!!! ATENCAO: o endereco JA aparece com fundos gastos.")
            log("!!! A carteira do #71 pode ja ter sido aberta. Verifique.")
            encerrar_minerador()
            return

    if args.so_checar:
        return

    saldo_base = base["saldo"] if base else None

    # --- laco de vigilancia ---
    while True:
        time.sleep(args.intervalo)
        try:
            agora_dados = consultar()
        except Exception as e:   # noqa: BLE001
            log(f"(consulta falhou, segue vigiando) {e}")
            continue

        btc = agora_dados["saldo"] / 1e8
        aberta = (
            agora_dados["gasto"] > 0
            or agora_dados["gasto_mempool"] > 0
            or (saldo_base is not None and agora_dados["saldo"] < saldo_base)
        )

        if aberta:
            log("#" * 64)
            log("### CARTEIRA ABERTA! Fundos foram movidos no endereco do #71.")
            log(f"### saldo agora: {btc:.8f} BTC | gasto: {agora_dados['gasto']} sat "
                f"| gasto na mempool: {agora_dados['gasto_mempool']} sat")
            log("### O puzzle #71 foi resolvido por alguem. Encerrando tudo.")
            log("#" * 64)
            encerrar_minerador()
            return

        # linha de base se a primeira consulta tinha falhado
        if saldo_base is None:
            saldo_base = agora_dados["saldo"]

        log(f"ok ({agora_dados['fonte']}): saldo {btc:.8f} BTC, intacto "
            f"| {agora_dados['txs']} tx")


if __name__ == "__main__":
    main()
