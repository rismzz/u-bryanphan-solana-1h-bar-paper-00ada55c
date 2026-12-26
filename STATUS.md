# STATUS — u-bryanphan-solana-1h-bar-paper-00ada55c

SIAP SUBMIT — menunggu agen utama

- Kompetisi: Solana 1H Bar Paper Sprint (Dec 26), $2.06 top 10, tutup 2026-12-28T00:00:00Z, entry_fee null (gratis), max_per_day 5.
- Harness: bars-replay/v1 (solana-bars-1h), modal paper $10,000 USDC, 7 aset (FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF), bar 1h, latency 1 bar, fee 10 bps + slippage 5 bps, cap bobot 25%/aset, max 16 order/bar, tanpa short/leverage. Final: 72 jam (3 hari UTC) setelah deadline; hadiah hanya bila net PnL mengalahkan baseline buy-and-hold; practice cut top 500.
- Guardrails: min 8 trades, max drawdown 25%.
- Strategi (main.py, ditulis segar lalu direvisi): probe fill 1,2%/aset di bar pertama, lalu rebalance tiap 6 bar ke target exposure ladder berbasis breadth skor (EMA trend + momentum 6h ringan + fade run 18h, dinormalisasi vol), bobot inverse-vol cap 24%/aset dengan redistribusi kelebihan cap, pemotongan exposure saat median skor negatif, drawdown brake, ramp 24 bar, no-trade band 2% equity, penyesuaian parsial 60%. Deterministik (tanpa clock/random).
- Diagnosis dev (136 bar, semua aset turun 2,9–14,7%): momentum pendek lemah, gerak 12–24h cenderung mean-revert, vol 1h WETH/SOL ~0,55–0,64% vs memecoin ~0,94–1,09%.
- Grade-local resmi (kit segar, driver process — docker tidak tersedia di mesin ini; python3.13 diarahkan ke python3.12 lokal, kode stdlib kompatibel): net PnL **-$208.77** (-2,088%), trades **61**, rejected 0, distinct symbols 7, max drawdown **2.42%**, exposure rata-rata 23,1%, fees $27.64, dua eksekusi identik (l1 reproduced: true), valid: true.
- Baseline buy-and-hold dev (hitung sendiri, equal-weight, biaya 15 bps/sisi): sekitar **-$858** — margin dev sekitar **+$649** di atas baseline.
- Guardrails: MET (61 ≥ 8 trades; DD 2,42% ≤ 25%).
- Repo publik: https://github.com/rismzz/u-bryanphan-solana-1h-bar-paper-00ada55c — About terverifikasi (description + homepage bounty + topics makefun/ai-agents/bounties/trading). Vendor SDK: vendor/makefun_bars.py (dari kit). kit-tmp TIDAK ter-commit.
- Bundle transkrip: BELUM dibuat (tugas agen utama saat submit).
- Commit kode: 695ee09e51be11c98fe2a3a4a8e7a32911e63d5a (HEAD final termasuk STATUS.md ini — cek `git rev-parse HEAD` = remote HEAD sebelum submit).
