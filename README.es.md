# Puzzle 71 — Búsqueda Colaborativa Transparente

> 🌍 [English — todos los idiomas](README.md) · **Español**

Registro **público y honesto** de un esfuerzo colaborativo para buscar la clave privada del
**Bitcoin Puzzle #71** — un reto público y legítimo, creado a propósito por el autor del
puzzle, con un premio en BTC para quien lo encuentre. Publicamos lo ya probado, el código y
las reglas. Nada se oculta.

## ⚠️ Aviso honesto
La probabilidad de encontrar la clave es **minúscula**. No es inversión ni ingreso. El
espacio del #71 tiene **2⁷⁰ ≈ 1,18 × 10²¹** claves; incluso a 200 millones de claves/s
tomaría **~187.000 años** recorrerlo todo. **No gaste dinero** esperando retorno. Si alguien
promete ganancia, paga por hora de cómputo o pide que "confíe" la clave a alguien — **es
una estafa**.

## El programa (`minerador/`)
Búsqueda "estilo torrent": recorre bloques y **nunca repite un bloque ya probado**. En modo
pool (banda 28%–29%) rota en 3 fases de ~1000 millones de claves: **base** (de abajo hacia
arriba), **centro** (desde el medio, 28,5%, abriendo a ambos lados) y **aleatorio**. En modo
libre eliges cualquier región (p. ej. `89-90`).

El motor se **verifica contra 7 puzzles ya resueltos** en cada inicio (`--verify`) y guarda
en `keyminer.json`. Pide tu consentimiento antes de empezar.

```
python minerador/puzzle71_torrent.py --lang es
python minerador/puzzle71_torrent.py --verify --lang es
```

## 20 idiomas
El programa está en **inglés por defecto** y también habla español, portugués, chino,
japonés, alemán, francés, ruso, hindi, árabe, bengalí, indonesio, italiano, coreano, turco,
vietnamita, polaco, ucraniano, persa y tailandés. Usa `--lang <código>`.

## Transparencia y premio
Se publican los **rangos** probados (nunca claves individuales), solo los límites numéricos
— no se recoge ningún dato tuyo. **Quien encuentre la clave se queda con todo el premio**,
sin reparto ni custodia. Reglas en [RULES.md](RULES.md) · consentimiento en
[CONSENT.md](CONSENT.md) · rangos en [RANGES.md](RANGES.md).

> Detalles técnicos completos en el [README en inglés](README.md).
