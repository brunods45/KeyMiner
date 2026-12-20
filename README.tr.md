# Puzzle 71 — Şeffaf İşbirlikçi Arama

> 🌍 [English — tüm diller](README.md) · **Türkçe**

**Bitcoin Puzzle #71**'in özel anahtarını aramak için yürütülen işbirlikçi bir çabanın
**açık ve dürüst** kaydı — bu, bulmaca yazarının bilerek herkese açtığı meşru bir meydan
okumadır ve bulana BTC ödülü vardır. Test edilenleri, kaynak kodunu ve kuralları yayınlarız.
Hiçbir şey gizli değildir.

## ⚠️ Dürüst uyarı
Anahtarı bulma olasılığı **çok küçüktür**. Bu bir yatırım veya gelir değildir. #71 uzayında
**2⁷⁰ ≈ 1,18 × 10²¹** anahtar vardır; saniyede 200 milyon anahtarda bile hepsini taramak
**~187.000 yıl** sürer. **Getiri bekleyerek para harcamayın.** Biri garantili kâr vaat
ediyorsa, işlem saati başına ödeme yapıyorsa veya bulunan anahtarı birine "emanet etmenizi"
istiyorsa — **bu bir dolandırıcılıktır**.

## Program (`minerador/`)
"Torrent tarzı" arama: blokları tarar ve **daha önce test edilmiş bir bloğu asla
tekrarlamaz**. Havuz modunda (28%–29% bandı) her biri ~1 milyar anahtarlık 3 aşama arasında
döner: **base** (aşağıdan yukarıya), **center** (ortadan, %28,5, iki yana) ve **random**.
Serbest modda herhangi bir bölge seçersiniz (örn. `89-90`).

Program her başlangıçta motoru **zaten çözülmüş 7 bulmacaya** karşı doğrular (`--verify`) ve
`keyminer.json` dosyasına kaydeder. Başlamadan önce onayınızı ister.

```
python minerador/puzzle71_torrent.py --lang tr
python minerador/puzzle71_torrent.py --verify --lang tr
```

## 20 dil
Program **varsayılan olarak İngilizce**dir ve ayrıca Türkçe, Portekizce, İspanyolca, Çince,
Japonca, Almanca, Fransızca, Rusça, Hintçe, Arapça, Bengalce, Endonezce, İtalyanca, Korece,
Vietnamca, Lehçe, Ukraynaca, Farsça ve Tayca konuşur. `--lang <kod>` kullanın.

## Şeffaflık ve ödül
Yalnızca test edilen **aralıklar** yayınlanır (asla tek tek anahtarlar değil), yalnızca
sayısal sınırlar — hiçbir veriniz toplanmaz. **Anahtarı bulan tüm ödülü alır**, paylaşım ve
emanet olmadan. Kurallar: [RULES.md](RULES.md) · onay: [CONSENT.md](CONSENT.md) · aralıklar:
[RANGES.md](RANGES.md).

> Tüm teknik ayrıntılar [İngilizce README](README.md)'de.
