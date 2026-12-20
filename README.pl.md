# Puzzle 71 — Przejrzyste wspólne poszukiwanie

> 🌍 [English — wszystkie języki](README.md) · **Polski**

Publiczny i uczciwy zapis wspólnego wysiłku, by znaleźć klucz prywatny
**Bitcoin Puzzle #71** — publicznego i legalnego wyzwania, celowo udostępnionego przez autora
łamigłówki, z nagrodą w BTC dla znalazcy. Publikujemy to, co już przetestowano, kod źródłowy i
zasady. Nic nie jest ukryte.

## ⚠️ Uczciwe ostrzeżenie
Szansa na znalezienie klucza jest **znikoma**. To nie inwestycja ani dochód. Przestrzeń #71
ma **2⁷⁰ ≈ 1,18 × 10²¹** kluczy; nawet przy 200 milionach kluczy/s przejrzenie wszystkiego
zajęłoby **~187 000 lat**. **Nie wydawaj pieniędzy** w oczekiwaniu na zysk. Jeśli ktoś obiecuje
gwarantowany zysk, płaci za godzinę obliczeń albo prosi, byś "powierzył" komuś znaleziony
klucz — **to oszustwo**.

## Program (`minerador/`)
Wyszukiwanie "w stylu torrent": przechodzi bloki i **nigdy nie powtarza już przetestowanego
bloku**. W trybie pool (pasmo 28%–29%) rotuje 3 fazy po ok. 1 miliardzie kluczy: **base** (od
dołu do góry), **center** (od środka, 28,5%, w obie strony) i **random**. W trybie swobodnym
wybierasz dowolny region (np. `89-90`).

Przy każdym starcie program weryfikuje silnik względem **7 już rozwiązanych łamigłówek**
(`--verify`) i zapisuje do `keyminer.json`. Przed startem prosi o zgodę.

```
python minerador/puzzle71_torrent.py --lang pl
python minerador/puzzle71_torrent.py --verify --lang pl
```

## 20 języków
Program jest **domyślnie po angielsku** i mówi też po polsku, portugalsku, hiszpańsku,
chińsku, japońsku, niemiecku, francusku, rosyjsku, hindi, arabsku, bengalsku, indonezyjsku,
włosku, koreańsku, turecku, wietnamsku, ukraińsku, persku i tajsku. Użyj `--lang <kod>`.

## Przejrzystość i nagroda
Publikuje się tylko przetestowane **zakresy** (nigdy pojedyncze klucze), jedynie granice
liczbowe — żadne Twoje dane nie są zbierane. **Kto znajdzie klucz, zatrzymuje całą nagrodę**,
bez podziału i bez przechowywania. Zasady: [RULES.md](RULES.md) · zgoda: [CONSENT.md](CONSENT.md)
· zakresy: [RANGES.md](RANGES.md).

> Pełne szczegóły techniczne w [README po angielsku](README.md).
