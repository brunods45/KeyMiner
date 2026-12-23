# KeyMiner GPU — secp256k1 100% na placa de vídeo (OpenCL)

Minerador do Puzzle #71 escrito **do zero** para rodar na **GPU** (AMD Radeon
RX 580, via OpenCL). Toda a matemática — aritmética de 256 bits mod p, curva
elíptica e os hashes SHA-256 + RIPEMD-160 — acontece **dentro da placa**. O
Python só orquestra (dispara os kernels e lê o que a GPU encontra); a CPU fica
praticamente parada.

## Por que OpenCL (e não CUDA)
CUDA é exclusivo da NVIDIA. A RX 580 é AMD (Polaris/Ellesmere), então usamos
**OpenCL**, que o próprio driver da placa fornece. A ponte Python↔GPU é o
`pyopencl`; o kernel `.cl` é compilado pelo driver na primeira execução.

## Arquivos
- `secp256k1.cl` — todo o código que roda na GPU (campo, curva, hashes, busca).
- `miner_gpu.py` — o controlador em Python (setup, benchmark, mineração).
- `test_field.py`, `test_ec.py`, `test_hash.py` — verificações contra a
  matemática de referência (cada estágio foi conferido antes do seguinte).
- `probe.py` — teste de sanidade do OpenCL + vazão bruta da placa.

## Como rodar
```
python miner_gpu.py --teste    # acha a chave conhecida do #70 (prova de que funciona)
python miner_gpu.py --bench    # mede a velocidade (M chaves/s)
python miner_gpu.py            # minera a faixa do #71 (demonstracao)
```
Os testes de verificação:
```
python test_field.py   # add/mul/inv de 256 bits
python test_ec.py      # k*G
python test_hash.py    # hash160
```

## Verificação (tudo conferido contra referência, 0 divergência)
| Estágio | O que faz | Resultado |
|---|---|---|
| Campo 256-bit | soma / mult / inverso mod p | 4096 casos OK |
| Curva | chave pública k·G | 32 escalares OK |
| Hashes | SHA-256 + RIPEMD-160 → hash160 | OK |
| Busca | varre e compara ao alvo | **achou a chave real do #70** |

## Velocidade (RX 580, medida)
A chave da performance é a **inversão em lote (truque de Montgomery)**: cada
thread cuida de `GRP` chaves e gasta **um único** inverso modular por passo para
o grupo inteiro, em vez de um por chave (o inverso é a operação mais cara).

| Versão | Velocidade |
|---|---|
| Ingênua (1 inverso por chave) | ~0,9 M chaves/s |
| Lote GRP=8 | ~9 M chaves/s |
| Lote GRP=16 | ~16 M chaves/s |
| Lote GRP=32 | ~24 M chaves/s |
| **Lote GRP=64** | **~35 M chaves/s** |

Ajuste `GRP` no topo de `secp256k1.cl` **e** em `miner_gpu.py` (têm que bater).
GRP maior = mais rápido, mas a **primeira** compilação do kernel demora mais
(depois fica em cache). GRP=32 liga quase na hora; GRP=64 leva alguns minutos
para compilar na 1ª vez.

## Notas honestas
- ~35 M chaves/s é **centenas de vezes** mais rápido que o Python puro, mas
  ainda **minúsculo** perto do tamanho do #71 (~1,18 sextilhão de chaves). Nenhum
  minerador caseiro muda a chance real de achar a chave; isto é aprendizado e
  demonstração de engenharia, não uma estratégia de enriquecer.
- O compilador OpenCL dessa Polaris (HSAIL) miscompila `struct` com arrays e
  corpos inlined muito grandes — por isso o código usa arrays `u256` separados e
  separa `scalar_mul` (ponto inicial) do stepping em kernels diferentes.
- Limite de watchdog (TDR) do Windows: cada lançamento de kernel precisa durar
  menos de ~2 s, senão o Windows reseta a GPU. Por isso a busca é fatiada em
  lotes curtos.
