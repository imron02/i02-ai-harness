# Panduan penggunaan

Mulai dengan [quickstart di README](../README.md#mulai-dengan-satu-tugas-nextjs) untuk menyiapkan terminal dan mencoba alur pertama. Contoh di sini memakai `HARNESS_DIR` sebagai path absolut ke folder i02 AI Harness. Jalankan perintah workflow dari root aplikasi, yaitu direktori aplikasi yang kamu siapkan dengan `init`.

## Workflow otomatis

Gunakan alur ini jika ingin harness menjalankan tahapan tugas dan mencatat hasilnya. Mulailah dengan memilih profil, lalu periksa kondisi aplikasi sebelum memberikan tugas.

### Pilih profil dan skill

Profil adalah pilihan framework yang menentukan skill dan jalur pemeriksaan yang digunakan. `init` mendeteksi profil dari dependensi di `package.json` atau `composer.json`, atau dari file konfigurasi framework di folder target. Skill adalah panduan kerja untuk agent. Mulai dengan satu skill sesuai aplikasi:

| Aplikasi | Profil | Contoh perintah dari root aplikasi |
| --- | --- | --- |
| Next.js | `nextjs` | `"$HARNESS_DIR/harness" init --agent codex --skill next-dev-loop` |
| Expo | `expo` | `"$HARNESS_DIR/harness" init --agent codex --skill expo-router` |
| Laravel | `laravel` | `"$HARNESS_DIR/harness" init --agent codex --skill laravel-best-practices` |

Gunakan `--dry-run` untuk memeriksa pilihan skill serta melihat profil dan lokasi file sebelum setup menulis apa pun. Jika muncul `No supported framework detected`, cek folder dengan `pwd` dan pindah ke direktori yang berisi manifest aplikasi. Untuk proyek yang profilnya perlu ditentukan secara eksplisit, tambahkan `--stack nextjs`, `--stack expo`, atau `--stack laravel`. Ulangi `--stack` untuk memilih beberapa profil.

Di terminal interaktif, jalankan `"$HARNESS_DIR/harness" setup` untuk memilih cakupan global atau proyek. Untuk proyek baru, menu menerima nama skill dipisah koma, `all`, atau `skip`. Jika profil tidak terdeteksi, pilih nama profil dari daftar.

Untuk memilih lewat argumen, gunakan `--all` untuk semua skill pada profil aktif, atau ulangi `--skill NAME` untuk memilih beberapa. Tanpa pilihan tersebut, `init` menggunakan skill yang tersimpan dalam konfigurasi proyek jika ada. `init` bisa dijalankan dari folder lain dengan memberikan path aplikasi sebagai argumen. [Daftar profil dan skill](referensi-cli.md#profil-framework)

### Periksa kondisi awal dan baca hasilnya

```bash
"$HARNESS_DIR/harness" test
```

Perintah ini memakai script aplikasi yang tersedia, seperti lint, typecheck, tes, dan build sesuai profil. Membaca hasilnya sebelum memulai tugas membantu kamu mengetahui apakah proyek sudah punya masalah sejak awal.

| Hasil | Tindakan |
| --- | --- |
| `PASS` | Pemeriksaan itu lulus. `Validation: PASS` berarti pemeriksaan yang dijalankan lulus. |
| `SKIP` | Pemeriksaan itu belum dikonfigurasi di aplikasi. |
| `FAIL` | Baca nama pemeriksaan dan pesan error untuk mengetahui apa yang gagal. |
| `BLOCKED` | Periksa sebab yang dicetak, misalnya alat atau dependensi belum tersedia. Jika pesannya `no checks ran`, pakai petunjuk repo untuk mengaktifkan pemeriksaan aplikasi yang sesuai, lalu jalankan kembali. |

### Tinjau rencana dan laporan

```bash
"$HARNESS_DIR/harness" develop "Tambahkan filter produk" --agent codex --approve-before implementation
"$HARNESS_DIR/harness" status
```

Tinjau `tasks/plan.md` dan `tasks/todo.md` saat status menunjukkan persetujuan tertunda. Jalankan `harness resume ID --approve` setelah rencana disetujui. Tanpa checkpoint yang diminta, workflow berjalan otomatis.

Setiap fase menyimpan rencana, daftar tugas, dan hasilnya di `.harness/runs/ID/`. Saat pemeriksaan gagal, agent dapat memperbaikinya dalam sesi testing yang sama. Perubahan setelah review dapat memicu review ulang. Gunakan `harness report ID` untuk melihat fase, perubahan, hasil pemeriksaan, dan masalah yang tersisa.

### Jeda dan lanjutkan tugas

Sebuah *run* adalah satu pelaksanaan tugas. ID run membantu kamu menemukan kembali progres dan laporannya.

Dari terminal lain di proyek yang sama, jalankan `harness pause ID`, `harness resume ID`, atau `harness cancel ID`. Permintaan jeda berlaku saat workflow mencapai checkpoint berikutnya. `harness usage ID` menampilkan metrik yang dilaporkan agent. Jalankan dry run untuk memeriksa routing sebelum mulai. Lihat [referensi konfigurasi dan CLI](referensi-cli.md#konfigurasi-model).

## Penggunaan manual

Pada jalur manual, kamu berbicara langsung dengan agent. Harness membantu menyiapkan instruksi dan skill, tetapi tidak menjalankan rangkaian tugas otomatis untukmu.

Pilih jalur ini jika ingin membuka agent sendiri dan menjalankan tugas dari sesinya. Script setup memakai Python 3.15+ dan Git.

| Agent | Opsi | Perilaku saat instalasi global |
| --- | --- | --- |
| Codex | `--agent codex` | Mendaftarkan hook global RTK. Buka sesi baru dan periksa status hook di sesi Codex jika diperlukan. |
| OpenCode | `--agent opencode` | Memasang plugin RTK global. Dibutuhkan OpenCode 1.18.29 atau lebih baru. |
| Oh My Pi | `--agent omp` | Mendaftarkan extension global RTK. |

Pemasangan skill umum secara global dan konfigurasi RTK bersifat opsional. RTK meringkas keluaran perintah terminal yang didukung. Contoh ini memakai OpenCode. Untuk Codex atau OMP, ubah nilai `--agent` dan nama executable yang kamu buka di langkah terakhir.

```bash
HARNESS_DIR="/path/ke/i02-ai-harness"
cd "/path/ke/aplikasi-nextjs"
python3.15 "$HARNESS_DIR/scripts/setup_project.py" "$PWD" --agent opencode --skill next-dev-loop --dry-run
python3.15 "$HARNESS_DIR/scripts/setup_project.py" "$PWD" --agent opencode --skill next-dev-loop
opencode
```

Jika ingin memasang skill umum dan RTK, jalankan `python3.15 "$HARNESS_DIR/scripts/install.py" --agent opencode`. Tambahkan `--skip-rtk` jika hanya ingin memasang skill umum. Gunakan `doctor.py` untuk memeriksa instalasi agent dan RTK. Doctor tetap memeriksa RTK sehingga akan melaporkan kegagalan jika RTK atau registrasinya belum tersedia. [Referensi instalasi dan diagnosis](referensi-cli.md)

## Isi instruksi proyek dan buka sesi baru

Jika `AGENTS.md` belum ada, setup menggabungkan template framework yang aktif dengan tautan ke panduan workflow dan skill yang tersedia. Lengkapi file dengan tujuan aplikasi, lokasi bagian utama kode, perintah untuk menyiapkan dependensi dan menjalankan tes, serta aturan proyek yang harus diketahui agent. [Template framework](../templates/)

Untuk proyek yang sudah punya `AGENTS.md`, salin prompt peninjauan dari keluaran setup ke sesi agent interaktif. Agent meninjau aturan lama dan usulan terbaru, lalu meminta persetujuan per penambahan atau penggantian. Aturan lokal yang kamu pertahankan tetap berlaku. [Prosedur peninjauan](../core/workflows/harness.md#existing-agentsmd-review)

Buka sesi baru dari direktori aplikasi. Cari skill yang relevan di daftar skill agent. Jika ragu skill dipasang di mana, lihat baris `Skill scope` pada keluaran setup atau doctor. Pada Codex, tinjau hook RTK melalui `/hooks` jika diminta. Untuk menguji integrasi, minta agent menjalankan perintah yang didukung seperti `git status` tanpa prefiks, lalu periksa pemakaian dengan `rtk gain`. Doctor memeriksa registrasi global.

Skill lintas-agent menggunakan lokasi yang sama untuk agent yang berbeda. Saat pindah agent, gunakan `install.py --agent` dengan agent baru untuk menyiapkan integrasinya. Instalasi skill yang sudah tersedia dapat digunakan kembali.

## Atur monorepo

Dalam monorepo, pilih direktori tempat agent akan bekerja. Jika setiap aplikasi memiliki manifest sendiri, siapkan masing-masing aplikasi secara terpisah.

Setup membaca manifest yang berada langsung di direktori target. Untuk aplikasi yang punya manifest masing-masing, arahkan setup ke direktori aplikasinya. Jika agent bekerja dari root monorepo dan perlu beberapa profil di sana, pilih semuanya lewat opsi `--stack` yang diulang.

```bash
python3.15 "$HARNESS_DIR/scripts/setup_project.py" "/path/ke/monorepo/apps/mobile" --agent codex --skill expo-router
python3.15 "$HARNESS_DIR/scripts/setup_project.py" "/path/ke/monorepo" --agent codex --stack laravel --stack nextjs --stack expo --all --dry-run
```

Pilih `--all` atau ulangi `--skill NAME`; misalnya `--skill expo-router --skill expo-data-fetching`. Skrip `setup_project.py` memerlukan pilihan skill eksplisit saat dijalankan secara noninteraktif. Jika beberapa framework sudah tercantum di manifest pada direktori target yang sama, setup dapat mendeteksi semuanya dalam satu kali jalan.

## Tambah skill sesuai kebutuhan

Gunakan `install_skills.py` untuk memasang skill tanpa membuat `AGENTS.md`. Pilih scope global untuk skill yang dipakai di banyak proyek, atau scope proyek untuk skill yang hanya dibutuhkan satu aplikasi.

```bash
python3.15 "$HARNESS_DIR/scripts/install_skills.py" --global --agent codex --skill code-review-and-quality
python3.15 "$HARNESS_DIR/scripts/install_skills.py" --project "/path/ke/aplikasi" --agent codex --skill expo-upgrade
```

`code-review-and-quality` berasal dari bagian `general` di katalog dan dipasang menggunakan scope global. Saat menjalankan setup noninteraktif, pilih nama skill dari profil yang terdeteksi atau yang ditentukan lewat `--stack`. Daftar setiap profil tersedia di [referensi perintah](referensi-cli.md).
