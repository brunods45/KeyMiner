# Puzzle 71 — Pencarian Kolaboratif yang Transparan

> 🌍 [English — semua bahasa](README.md) · **Bahasa Indonesia**

Catatan **publik dan jujur** dari upaya kolaboratif mencari kunci privat
**Bitcoin Puzzle #71** — tantangan publik dan sah yang sengaja dibuat terbuka oleh pembuat
puzzle, dengan hadiah BTC bagi yang menemukannya. Kami mempublikasikan apa yang sudah diuji,
kode sumber, dan aturannya. Tidak ada yang disembunyikan.

## ⚠️ Peringatan jujur
Peluang menemukan kunci **sangat kecil**. Ini bukan investasi, bukan penghasilan. Ruang #71
memiliki **2⁷⁰ ≈ 1,18 × 10²¹** kunci; bahkan pada 200 juta kunci/detik, menyapu semuanya
butuh **~187.000 tahun**. **Jangan keluarkan uang** dengan harapan untung. Jika ada yang
menjanjikan untung pasti, membayar per jam komputasi, atau meminta Anda "menitipkan" kunci
kepada seseorang — **itu penipuan**.

## Programnya (`minerador/`)
Pencarian "gaya torrent": menyapu blok dan **tidak pernah mengulang blok yang sudah diuji**.
Dalam mode pool (pita 28%–29%) ia berputar melalui 3 fase sekitar 1 miliar kunci tiap fase:
**base** (dari bawah ke atas), **center** (dari tengah, 28,5%, ke dua sisi), dan **random**.
Dalam mode bebas Anda memilih wilayah mana pun (mis. `89-90`).

Setiap mulai, program memverifikasi mesin terhadap **7 puzzle yang sudah terpecahkan**
(`--verify`) dan menyimpan ke `keyminer.json`. Ia meminta persetujuan Anda sebelum mulai.

```
python minerador/puzzle71_torrent.py --lang id
python minerador/puzzle71_torrent.py --verify --lang id
```

## 20 bahasa
Program **default berbahasa Inggris** dan juga berbicara Bahasa Indonesia, Portugis,
Spanyol, Mandarin, Jepang, Jerman, Prancis, Rusia, Hindi, Arab, Bengali, Italia, Korea,
Turki, Vietnam, Polandia, Ukraina, Persia, dan Thai. Gunakan `--lang <kode>`.

## Transparansi dan hadiah
Hanya **rentang** yang diuji yang dipublikasikan (tidak pernah kunci individual), hanya batas
numerik — tidak ada data Anda yang dikumpulkan. **Siapa pun yang menemukan kunci menyimpan
seluruh hadiah**, tanpa pembagian dan tanpa penitipan. Aturan: [RULES.md](RULES.md) ·
persetujuan: [CONSENT.md](CONSENT.md) · rentang: [RANGES.md](RANGES.md).

> Detail teknis lengkap di [README bahasa Inggris](README.md).
