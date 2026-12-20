# Puzzle 71 — Ricerca collaborativa trasparente

> 🌍 [English — tutte le lingue](README.md) · **Italiano**

Registro pubblico e onesto di uno sforzo collaborativo per cercare la chiave privata del
**Bitcoin Puzzle #71** — una sfida pubblica e legittima, creata apposta dall'autore del
puzzle, con un premio in BTC per chi la trova. Pubblichiamo ciò che è già stato testato, il
codice sorgente e le regole. Niente è nascosto.

## ⚠️ Avviso onesto
La probabilità di trovare la chiave è **minuscola**. Non è un investimento né un reddito. Lo
spazio del #71 ha **2⁷⁰ ≈ 1,18 × 10²¹** chiavi; anche a 200 milioni di chiavi/s servirebbero
**~187.000 anni** per scorrerlo tutto. **Non spendere denaro** aspettandoti un ritorno. Se
qualcuno promette profitti garantiti, paga all'ora di calcolo o ti chiede di "affidare" la
chiave a una persona — **è una truffa**.

## Il programma (`minerador/`)
Ricerca "stile torrent": scorre blocchi e **non ripete mai un blocco già testato**. In
modalità pool (banda 28%–29%) ruota tra 3 fasi da circa 1 miliardo di chiavi ciascuna:
**base** (dal basso verso l'alto), **center** (dal centro, 28,5%, verso i due lati) e
**random**. In modalità libera scegli qualsiasi regione (es. `89-90`).

A ogni avvio il programma verifica il motore contro **7 puzzle già risolti** (`--verify`) e
salva in `keyminer.json`. Chiede il tuo consenso prima di iniziare.

```
python minerador/puzzle71_torrent.py --lang it
python minerador/puzzle71_torrent.py --verify --lang it
```

## 20 lingue
Il programma è **in inglese per impostazione predefinita** e parla anche italiano,
portoghese, spagnolo, cinese, giapponese, tedesco, francese, russo, hindi, arabo, bengalese,
indonesiano, coreano, turco, vietnamita, polacco, ucraino, persiano e thai. Usa
`--lang <codice>`.

## Trasparenza e premio
Si pubblicano solo gli **intervalli** testati (mai le singole chiavi), solo i limiti numerici
— nessun tuo dato viene raccolto. **Chi trova la chiave tiene tutto il premio**, senza
divisione e senza custodia. Regole: [RULES.md](RULES.md) · consenso: [CONSENT.md](CONSENT.md)
· intervalli: [RANGES.md](RANGES.md).

> Dettagli tecnici completi nel [README in inglese](README.md).
