#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Checagem de rede: o puzzle #71 ja foi resolvido?

Consulta o saldo do endereco publico do #71 em APIs publicas de blockchain.
Se as moedas ja sairam (houve qualquer gasto), o puzzle foi resolvido por
alguem -> nao faz sentido continuar minerando.

Nao envia NENHUM dado pessoal: so consulta um endereco publico.
"""
import json, urllib.request

ADDR_71 = "1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU"
APIS = [
    "https://blockstream.info/api/address/",
    "https://mempool.space/api/address/",
]

def status_71(timeout=15):
    """
    Retorna (resolvido, saldo_btc, detalhe).
      resolvido = True  -> moedas movidas (puzzle resolvido)
      resolvido = False -> moedas intactas (em aberto)
      resolvido = None  -> nao deu pra checar a rede
    """
    ultimo = "sem resposta"
    for base in APIS:
        try:
            req = urllib.request.Request(base + ADDR_71,
                                         headers={"User-Agent": "keyminer-checker"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                j = json.loads(r.read().decode("utf-8"))
            cs = j.get("chain_stats", {})
            funded = int(cs.get("funded_txo_sum", 0))
            spent  = int(cs.get("spent_txo_sum", 0))
            saldo = (funded - spent) / 1e8
            fonte = base.split("/")[2]
            detalhe = (f"{fonte}: recebido={funded/1e8:.8f} gasto={spent/1e8:.8f} "
                       f"saldo={saldo:.8f} BTC")
            return (spent > 0), saldo, detalhe
        except Exception as ex:
            ultimo = str(ex)
            continue
    return None, None, f"nao deu pra checar a rede ({ultimo})"

def bloquear_se_resolvido():
    """
    Imprime o status do #71 na rede.
    Retorna True se o programa deve PARAR (ja resolvido por alguem).
    Em caso de erro de rede, retorna False (nao bloqueia so por a API estar fora).
    """
    print("\nChecando na rede se o #71 ja foi resolvido...")
    resolvido, saldo, detalhe = status_71()
    print(f"  {detalhe}")
    if resolvido is True:
        print("\n" + "="*70)
        print("*** O PUZZLE #71 JA FOI RESOLVIDO: as moedas foram movidas. ***")
        print("*** NAO vou rodar. Nao ha mais o que procurar.              ***")
        print("="*70)
        return True
    if resolvido is None:
        print("  (aviso: nao confirmei na rede; vou continuar mesmo assim)")
    else:
        print("  #71 EM ABERTO (moedas intactas). Pode rodar.")
    return False

if __name__ == "__main__":
    bloquear_se_resolvido()
