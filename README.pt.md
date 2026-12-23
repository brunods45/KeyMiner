# Puzzle 71 — Busca Colaborativa Transparente

> 🌍 [English — todos os idiomas](README.md) · **Português**

Registro **público e honesto** de um esforço colaborativo para procurar a chave privada do
**Bitcoin Puzzle #71** — um desafio público e legítimo, criado de propósito pelo autor do
puzzle, com um prêmio em BTC para quem achar. Publicamos o que já foi testado, o código e
as regras. Nada é escondido.

## ⚠️ Aviso honesto
A chance de achar a chave é **minúscula**. Não é investimento, não é renda. O espaço do #71
tem **2⁷⁰ ≈ 1,18 × 10²¹** chaves; mesmo a 200 milhões de chaves/s levaria **~187.000 anos**
pra varrer tudo. **Não gaste dinheiro** esperando retorno. Se alguém prometer lucro, pagar
por hora de processamento, ou pedir pra você "confiar" a chave a alguém — **é golpe**.

## O programa (`minerador/`)
Busca "estilo torrent": varre blocos e **nunca repete um bloco já testado**. No modo pool
(faixa 28%–29%) gira em 3 fases de ~1 bilhão de chaves: **base** (de baixo pra cima),
**centro** (a partir do meio, 28,5%, abrindo pros dois lados) e **aleatório**. No modo livre
você escolhe qualquer região (ex.: `89-90`).

O motor é **verificado contra 7 puzzles já resolvidos** a cada início (`--verify`), e salva
em `keyminer.json`. Ele pede seu consentimento antes de começar.

```
python minerador/puzzle71_torrent.py --lang pt
python minerador/puzzle71_torrent.py --verify --lang pt
```

## Mineração na GPU AMD (`gpu/`) — muito mais rápido
Agora o projeto tem um **minerador de GPU escrito do zero em OpenCL** (`gpu/`), pra que
placas **AMD Radeon** (e qualquer GPU com OpenCL) possam participar. Toda a matemática da
secp256k1 — aritmética de 256 bits, a curva elíptica e os hashes SHA-256 + RIPEMD-160 —
roda **dentro da placa**; o Python só alimenta faixas e lê o que a GPU acha. Ele entra no
**mesmo pool** (faixa 28%–29%, os mesmos 3 modos, 1 bilhão de chaves cada) e envia as
faixas testadas pro mesmo servidor.

**Como evoluiu (medido numa Radeon RX 580, 32 CUs):**

| Versão | Velocidade |
|---|---|
| Python puro (CPU) | ~0,01–1 M chaves/s |
| GPU, ingênua (1 inverso modular por chave) | ~0,9 M chaves/s |
| GPU + inversão em lote, GRP=8 | ~9 M chaves/s |
| GPU + inversão em lote, GRP=16 | ~16 M chaves/s |
| GPU + inversão em lote, GRP=32 (padrão) | ~24 M chaves/s |
| GPU + inversão em lote, GRP=64 | ~35 M chaves/s |

O truque principal é a **inversão em lote (Montgomery)**: cada thread da GPU cuida de um
grupo de chaves e gasta **um** inverso modular (a operação mais cara) para o grupo todo,
em vez de um por chave.

**Ligue sua placa AMD (rápido):**
```
# 1) Precisa do driver da GPU AMD (que já traz o runtime OpenCL) e do Python 3.
# 2) Instale a ponte Python <-> GPU (pacote pronto, sem precisar compilar):
pip install pyopencl numpy

# 3) Prove que funciona (acha a chave já conhecida do Puzzle #70 na sua GPU):
python gpu/miner_gpu.py --teste

# 4) Meça a velocidade da sua placa:
python gpu/miner_gpu.py --bench

# 5) Minere o pool do #71 na GPU (faixa 28-29, 3 modos, envia pro servidor):
python gpu/miner_gpu_pool.py
```

Quer mais velocidade? Aumente `GRP` (8 → 16 → 32 → 64) nos **dois** arquivos:
`gpu/secp256k1.cl` (o `#define GRP`) e `gpu/miner_gpu_pool.py`. GRP maior é mais rápido,
mas a **primeira** compilação do kernel demora mais (depois fica em cache). GRP=32 compila
em segundos e é um bom padrão. Detalhes do projeto, a verificação de cada etapa e as
manhas do compilador OpenCL da Polaris estão em [`gpu/README.md`](gpu/README.md).

> O mesmo aviso honesto de sempre: mesmo ~35 M chaves/s é **nada** perto de 1,18 × 10²¹
> chaves. Varrer a faixa inteira do #71 nesse ritmo ainda levaria da ordem de **1 milhão
> de anos**. Isto é prática de engenharia e um desafio divertido — **não** é um jeito de
> ficar rico. Não compre hardware esperando retorno.

## 20 idiomas
O programa é **inglês por padrão** e também fala português, espanhol, chinês, japonês,
alemão, francês, russo, hindi, árabe, bengali, indonésio, italiano, coreano, turco,
vietnamita, polonês, ucraniano, persa e tailandês. Use `--lang <código>`.

## Transparência e prêmio
Publicam-se as **faixas** testadas (nunca chaves individuais), só os limites numéricos —
nenhum dado seu é coletado. **Quem achar a chave fica com o prêmio inteiro**, sem divisão e
sem custódia. Regras em [RULES.md](RULES.md) · consentimento em [CONSENT.md](CONSENT.md) ·
faixas em [RANGES.md](RANGES.md).

> Detalhes técnicos completos no [README em inglês](README.md).
