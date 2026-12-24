# Crypto Paper Agent

Scanner Binance Spot berbasis Python, berjalan terjadwal di GitHub Actions, menyimpan paper wallet IDR dalam JSON, dan menampilkan dashboard statis Netlify. Tidak ada endpoint order dan tidak ada eksekusi order asli.

## Struktur
```text
.
├── .github/workflows/sim.yml
├── scripts/sim_bot.py
├── data/wallet.json
├── data/signals.json
├── public/index.html
├── public/data/wallet.json
├── public/data/signals.json
└── netlify.toml
```

## Jalankan lokal
```bash
python -m pip install requests
python scripts/sim_bot.py
```

Parameter dapat diubah melalui environment variables: `INITIAL_CASH_IDR`, `MAX_ALLOCATION_IDR`, `MAX_OPEN_POSITIONS`, `STOP_LOSS_PCT`, `TAKE_PROFIT_PCT`, `COST_PER_SIDE`, `MIN_QUOTE_VOLUME_USDT`, `MAX_UNIVERSE`, `MIN_SIGNAL_SCORE`.

## Deploy GitHub
1. Buat repository baru, lalu upload semua isi folder ini ke root repository (termasuk `.github`).
2. Pastikan Settings → Actions → General → Workflow permissions mengizinkan read/write jika diperlukan.
3. Buka Actions, aktifkan workflow, lalu jalankan `Hourly Crypto Paper Agent` dengan Run workflow untuk tes.
4. Periksa hasil di `data/wallet.json`, `data/signals.json`, dan salinannya di `public/data/`.

Workflow cron `7 * * * *` dijadwalkan setiap jam pada menit ke-7 UTC. GitHub Actions dapat menunda cron saat beban tinggi.

## Deploy Netlify
1. Netlify → Add new site → Import an existing project → pilih repository GitHub.
2. Build command kosong; Publish directory `public`.
3. Deploy. Dashboard mengambil JSON dari `./data/`.
4. Saat workflow mengubah JSON dan push commit, Netlify akan membangun ulang situs dari repo.

## Reset paper wallet
Hentikan workflow sementara, ubah `data/wallet.json` menjadi saldo awal 1.000.000 IDR dengan `positions`, `trades`, dan `equity_history` kosong, commit, lalu jalankan workflow lagi.

## Catatan
- Konversi mengasumsikan 1 USDT ≈ 1 USD, dikalikan kurs USD/IDR publik; bukan kurs transaksi USDT/IDR Pluang.
- Biaya+slippage 0,5% dikenakan pada setiap sisi (beli dan jual).
- SL/TP dicek hanya ketika workflow berjalan sekitar per jam, bukan tick-by-tick. Harga dapat melewati level di antara dua pemeriksaan.
- Skor teknikal adalah heuristik, bukan probabilitas profit terkalibrasi atau AI.
- Tidak diperlukan API key Binance. Jangan menambahkan key trading untuk sistem ini.
