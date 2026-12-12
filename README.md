# i02 AI Harness

i02 AI Harness membantu kamu mengerjakan tugas pemrograman bersama agent AI: menyusun rencana, mengubah kode, menjalankan pemeriksaan, dan meninjau hasilnya. Harness mendukung aplikasi **Expo**, **Laravel**, dan **Next.js**, dengan Codex CLI, OpenCode, atau Oh My Pi (OMP).

Mulai dengan contoh Next.js di bawah. Untuk framework atau agent lain, lihat [panduan penggunaan](docs/panduan-penggunaan.md).

## Mulai dengan satu tugas Next.js

Dalam contoh ini, harness disimpan di satu folder dan aplikasi yang akan diubah berada di folder lain. Semua perintah dijalankan dari folder aplikasi.

Sebelum mulai, siapkan `pyenv`, Python 3.15, Git, dan Codex CLI yang sudah login. Jalankan `pyenv install 3.15` jika versi proyek belum terpasang. `.python-version` memilih interpreter proyek. Contoh ini memakai aplikasi Next.js yang sudah ada di repositori Git. Ikuti petunjuk aplikasi untuk memasang dependensinya sebelum menjalankan pemeriksaan.

### 1. Buka folder aplikasi

Dalam contoh ini, ada dua folder yang perlu dibedakan. **Folder harness** berisi file `harness` dari repo ini. **Folder aplikasi** berisi kode yang ingin kamu ubah, misalnya `package.json` aplikasi Next.js. Ganti kedua contoh path di bawah dengan path di komputermu.

```bash
export PYENV_VERSION=3.15
HARNESS_DIR="/path/ke/i02-ai-harness"
cd "/path/ke/aplikasi-nextjs"
pwd
"$HARNESS_DIR/harness" --help
```

`pwd` menampilkan folder aplikasi. Perintah terakhir menampilkan daftar perintah harness. Jalankan langkah selanjutnya di terminal yang sama agar `HARNESS_DIR` tetap tersedia.

### 2. Siapkan proyek dan periksa kondisi awal

```bash
"$HARNESS_DIR/harness" setup --global --agent codex --skill planning-and-task-breakdown --skill code-simplification --skill code-review-and-quality
"$HARNESS_DIR/harness" init --agent codex --skill next-dev-loop
"$HARNESS_DIR/harness" test
```

`init` mendeteksi Next.js dan memasang `next-dev-loop`, panduan kerja untuk agent. Pada hasil setup, cari `Stack profiles: nextjs` untuk memastikan profil yang dipilih benar. Jika aplikasi sudah punya `AGENTS.md` yang berisi petunjuk kerja agent, setup mempertahankannya dan menampilkan prompt untuk meninjau usulan perubahan.

`test` menjalankan pemeriksaan yang dikonfigurasi aplikasi. Lanjutkan saat muncul `Validation: PASS`. Jika muncul `FAIL` atau `BLOCKED`, baca nama pemeriksaan dan pesannya. [Arti hasil pemeriksaan](docs/panduan-penggunaan.md#periksa-kondisi-awal-dan-baca-hasilnya) · [Pilihan profil Expo, Laravel, dan Next.js](docs/panduan-penggunaan.md#pilih-profil-dan-skill)

### 3. Berikan satu tugas

```bash
"$HARNESS_DIR/harness" develop "Tambahkan filter produk berdasarkan kategori" --agent codex --dry-run
"$HARNESS_DIR/harness" develop "Tambahkan filter produk berdasarkan kategori" --agent codex
```

Ganti contoh tugas dengan perubahan kecil yang relevan untuk aplikasimu. `--dry-run` menampilkan fase dan model tanpa menjalankan agent. Jalankan perintah kedua setelah memastikan perubahan lokal di Git sudah siap untuk digunakan. Catat ID run yang dicetak harness.

```bash
"$HARNESS_DIR/harness" status
"$HARNESS_DIR/harness" usage
"$HARNESS_DIR/harness" report
```

Gunakan `--approve-before implementation` jika ingin meninjau rencana sebelum kode berubah. Edit `models` di `.harness/config.json` untuk menetapkan model `reasoning` dan `execution` per agent. Konfigurasi global, override proyek, dan contoh OpenCode dan OMP tersedia di [referensi konfigurasi](docs/referensi-cli.md#konfigurasi-model).

## Apa yang terjadi setelah tugas dimulai?

Harness menjalankan fase perencanaan, implementasi, pengujian, dan review. Progres dan hasil disimpan di folder `.harness/` dalam aplikasi. Gunakan `status` untuk melihat progres dan `report` untuk membaca hasilnya. Jika kamu memilih checkpoint persetujuan, workflow berhenti sebelum fase tersebut sampai kamu melanjutkannya.

## Lanjutkan dari sini

- [Panduan penggunaan](docs/panduan-penggunaan.md#workflow-otomatis) untuk meninjau artefak, membaca laporan, atau melanjutkan run.
- [Penggunaan manual](docs/panduan-penggunaan.md#penggunaan-manual) untuk Codex, OpenCode, dan Oh My Pi.
- [Referensi perintah](docs/referensi-cli.md) untuk opsi CLI dan daftar skill tiap profil.
- [Pemeliharaan dan pemecahan masalah](docs/pemeliharaan.md) untuk update, konflik, dan workflow yang terputus.
- [Struktur repositori](docs/struktur-repository.md) untuk melihat lokasi template, kode, dan tes harness.
