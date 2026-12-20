# Puzzle 71 — Recherche collaborative transparente

> 🌍 [English — toutes les langues](README.md) · **Français**

Registre public et honnête d'un effort collaboratif pour chercher la clé privée du
**Bitcoin Puzzle #71** — un défi public et légitime, créé exprès par l'auteur du puzzle, avec
une récompense en BTC pour qui la trouve. Nous publions ce qui a déjà été testé, le code
source et les règles. Rien n'est caché.

## ⚠️ Avertissement honnête
La probabilité de trouver la clé est **minuscule**. Ce n'est ni un investissement ni un
revenu. L'espace du #71 compte **2⁷⁰ ≈ 1,18 × 10²¹** clés ; même à 200 millions de clés/s, il
faudrait **~187 000 ans** pour tout parcourir. **Ne dépensez pas d'argent** en espérant un
retour. Si quelqu'un promet un profit garanti, paie à l'heure de calcul, ou demande de
« confier » la clé à une personne — **c'est une arnaque**.

## Le programme (`minerador/`)
Recherche « façon torrent » : elle parcourt des blocs et **ne répète jamais un bloc déjà
testé**. En mode pool (bande 28%–29%) elle alterne 3 phases d'environ 1 milliard de clés
chacune : **base** (de bas en haut), **center** (depuis le milieu, 28,5%, vers les deux
côtés) et **random**. En mode libre, vous choisissez n'importe quelle région (ex. `89-90`).

À chaque démarrage, le programme vérifie le moteur contre **7 puzzles déjà résolus**
(`--verify`) et enregistre dans `keyminer.json`. Il demande votre consentement avant de
commencer.

```
python minerador/puzzle71_torrent.py --lang fr
python minerador/puzzle71_torrent.py --verify --lang fr
```

## 20 langues
Le programme est **en anglais par défaut** et parle aussi français, portugais, espagnol,
chinois, japonais, allemand, russe, hindi, arabe, bengali, indonésien, italien, coréen, turc,
vietnamien, polonais, ukrainien, persan et thaï. Utilisez `--lang <code>`.

## Transparence et récompense
On publie seulement les **plages** testées (jamais les clés individuelles), uniquement les
bornes numériques — aucune de vos données n'est collectée. **Celui qui trouve la clé garde
toute la récompense**, sans partage ni dépôt. Règles : [RULES.md](RULES.md) · consentement :
[CONSENT.md](CONSENT.md) · plages : [RANGES.md](RANGES.md).

> Détails techniques complets dans le [README en anglais](README.md).
