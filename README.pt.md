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
