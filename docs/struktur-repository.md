# Struktur repositori

Mulai dari [README](../README.md) untuk menyiapkan agent dan aplikasi. Gunakan peta ini saat ingin mencari kode, instruksi agent, atau tes di dalam harness.

| Lokasi | Isi dan kegunaan |
| --- | --- |
| [`harness`](../harness) | Launcher CLI untuk inisialisasi, memulai tugas, memeriksa status, melanjutkan fase, dan membaca laporan. |
| [`scripts/`](../scripts/) | Setup, loader konfigurasi dan profil, validator, workflow engine, serta adapter Codex, OpenCode, dan OMP. Engine menyimpan progres di `.harness/runs/` pada proyek aplikasi. |
| [`scripts/skills-catalog.json`](../scripts/skills-catalog.json) | Daftar skill upstream, pemetaan dependensi ke profil, dan commit yang digunakan untuk pengunduhan. |
| [`templates/`](../templates/) | Arahan Laravel, Next.js, dan Expo yang dirender ke `AGENTS.md` baru sesuai profil aplikasi. |
| [`core/`](../core/) | Sumber panduan workflow yang dipasang oleh setup, beserta referensi standar kualitas dan regresi. |
| [`tests/`](../tests/) | Tes integrasi installer dengan direktori sementara, agent tiruan, dan repositori Git fixture. |
| [`examples/`](../examples/) | Contoh konfigurasi OMP untuk ditinjau dan diterapkan secara manual bila relevan. |
| [`docs/`](../docs/) | Panduan penggunaan, referensi perintah, pemeliharaan, dan integrasi RTK. |

## Panduan kerja di `core/`

- Untuk menambah fitur, buka [alur pengembangan fitur](../core/workflows/feature-development.md).
- Untuk menelusuri dan memperbaiki bug, buka [alur perbaikan bug](../core/workflows/bug-fixing.md).
- Untuk meninjau perubahan, buka [alur tinjauan kode](../core/workflows/code-review.md).
- Untuk memeriksa apakah pekerjaan sudah selesai, buka [definition of done](../core/quality/definition-of-done.md), [quality gates](../core/quality/quality-gates.md), dan [kebijakan regresi](../core/quality/regression-policy.md).

## Uji perubahan pada harness

Jalankan dari direktori harness setelah mengubah installer atau katalog.

```bash
python3.15 tests/install.py
python3.15 tests/profiles.py
python3.15 tests/harness.py
python3.15 tests/autonomous.py
```

`tests/install.py` dan `tests/profiles.py` menguji instalasi dan profil dengan mirror lokal. `tests/harness.py` mencakup kompatibilitas tugas Codex lama. `tests/autonomous.py` mencakup pipeline baru untuk ketiga adapter dengan CLI tiruan, termasuk perubahan konfigurasi model, resume, pause, cancel, retry, dan quality gate. Semua tes ini dapat dijalankan tanpa akses GitHub atau akun provider.
