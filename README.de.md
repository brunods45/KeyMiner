# Puzzle 71 — Transparente gemeinsame Suche

> 🌍 [English — alle Sprachen](README.md) · **Deutsch**

Öffentliches, ehrliches Protokoll einer gemeinsamen Suche nach dem privaten Schlüssel des
**Bitcoin-Puzzles #71** — eine öffentliche, legitime Herausforderung, die der Autor des
Puzzles absichtlich öffentlich gemacht hat, mit einem BTC-Preis für den Finder. Wir
veröffentlichen das bereits Getestete, den Quellcode und die Regeln. Nichts wird verborgen.

## ⚠️ Ehrlicher Hinweis
Die Chance, den Schlüssel zu finden, ist **winzig**. Das ist keine Geldanlage und kein
Einkommen. Der Raum von #71 hat **2⁷⁰ ≈ 1,18 × 10²¹** Schlüssel; selbst mit 200 Millionen
Schlüsseln/s bräuchte man **~187.000 Jahre**, um alles abzusuchen. **Geben Sie kein Geld aus**
in Erwartung eines Gewinns. Wer garantierten Profit verspricht, pro Rechenstunde zahlt oder
verlangt, den Schlüssel jemandem „anzuvertrauen“ — **das ist Betrug**.

## Das Programm (`minerador/`)
Suche im „Torrent-Stil“: Sie durchläuft Blöcke und **wiederholt nie einen bereits getesteten
Block**. Im Pool-Modus (Band 28%–29%) rotiert sie durch 3 Phasen mit je ~1 Milliarde
Schlüsseln: **base** (von unten nach oben), **center** (ab der Mitte, 28,5%, nach beiden
Seiten) und **random**. Im freien Modus wählen Sie eine beliebige Region (z. B. `89-90`).

Bei jedem Start prüft das Programm die Engine gegen **7 bereits gelöste Puzzles** (`--verify`)
und speichert in `keyminer.json`. Es fragt vorher nach Ihrer Zustimmung.

```
python minerador/puzzle71_torrent.py --lang de
python minerador/puzzle71_torrent.py --verify --lang de
```

## 20 Sprachen
Das Programm ist **standardmäßig auf Englisch** und spricht außerdem Deutsch, Portugiesisch,
Spanisch, Chinesisch, Japanisch, Französisch, Russisch, Hindi, Arabisch, Bengali,
Indonesisch, Italienisch, Koreanisch, Türkisch, Vietnamesisch, Polnisch, Ukrainisch,
Persisch und Thai. Nutzen Sie `--lang <Code>`.

## Transparenz und Preis
Veröffentlicht werden nur die getesteten **Bereiche** (niemals einzelne Schlüssel), nur die
Zahlengrenzen — keine Ihrer Daten werden erfasst. **Wer den Schlüssel findet, behält den
gesamten Preis**, ohne Aufteilung und ohne Verwahrung. Regeln: [RULES.md](RULES.md) ·
Zustimmung: [CONSENT.md](CONSENT.md) · Bereiche: [RANGES.md](RANGES.md).

> Vollständige technische Details in der [englischen README](README.md).
