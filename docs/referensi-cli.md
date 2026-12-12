# Referensi perintah

Pada contoh di halaman ini, `HARNESS_DIR="/path/ke/i02-ai-harness"` menunjuk ke folder checkout harness. Jalankan launcher dan skrip dengan path itu agar perintah tetap bisa dipakai dari root aplikasi. Ganti `PATH` dengan path aplikasi dan `AGENT` dengan `codex`, `opencode`, atau `omp`. Untuk langkah pertama, ikuti [quickstart di README](../README.md#mulai-dengan-satu-tugas-nextjs).

| Bentuk perintah | Yang dilakukan |
| --- | --- |
| `python3.15 "$HARNESS_DIR/scripts/install.py" [--agent AGENT] [--all atau --skill NAME ...] [--skip-rtk] [--dry-run]` | Memasang skill umum secara global dan, secara default, menyiapkan RTK untuk agent pilihan. Jika `--agent` dihilangkan di terminal interaktif, skrip meminta pilihan agent. |
| `python3.15 "$HARNESS_DIR/scripts/setup_project.py" "PATH" --agent AGENT [--stack STACK ...] [--skill NAME ...] [--all] [--dry-run]` | Menyiapkan profil, skill, dan panduan. Membuat `PATH/AGENTS.md` jika file belum ada. |
| `python3.15 "$HARNESS_DIR/scripts/install_skills.py" --global --agent AGENT (--skill NAME ... atau --all) [--dry-run]` atau `python3.15 "$HARNESS_DIR/scripts/install_skills.py" --project "PATH" --agent AGENT [--stack STACK ...] [--skill NAME ...] [--all] [--dry-run]` | Memasang skill yang dipilih dan mencatatnya pada manifest scope tersebut. |
| `python3.15 "$HARNESS_DIR/scripts/update.py" [--global atau --project "PATH"] --agent AGENT [--dry-run]` | Memperbarui pilihan pada manifest scope tersebut. Default ke global. |
| `python3.15 "$HARNESS_DIR/scripts/doctor.py" [--global atau --project "PATH"] --agent AGENT` | Memeriksa manifest, skill, CLI agent, dan RTK. Default ke global. |
| `python3.15 "$HARNESS_DIR/scripts/validate.py" [--json] [--preflight]` | Menjalankan pemeriksaan dari root aplikasi. |

Gunakan tabel ini saat kamu sudah tahu tindakan yang ingin dilakukan. Untuk urutan langkah dari awal, ikuti panduan penggunaan.

Tanda kurung siku menandai bagian opsional. Jika tabel menampilkan dua scope, pilih salah satu. Untuk memilih beberapa profil atau skill, ulangi flag beserta nilainya, misalnya `--stack nextjs --stack expo` atau `--skill expo-router --skill expo-data-fetching`.

## Workflow otomatis

Untuk memakai contoh di tabel, jalankan `"$HARNESS_DIR/harness"` sebagai pengganti `harness`.

Jalankan launcher dari root aplikasi Git. `init` menerima path aplikasi. Perintah tugas memakai agent yang ditentukan melalui `--agent` atau konfigurasi proyek; default-nya adalah Codex.

| Perintah | Hasil |
| --- | --- |
| `harness setup --global --agent AGENT --all` | Memasang semua skill umum. Gunakan `--skill NAME` berulang untuk memilih sebagian. |
| `harness setup --project [PATH] --agent AGENT --skill NAME` | Menyiapkan proyek memakai jalur yang sama dengan `init`. Gunakan `--stack` jika framework tidak terdeteksi atau beberapa profil cocok. |
| `harness init [PATH] --agent AGENT [--stack STACK ...] [--skill NAME ...] [--all] [--dry-run]` | Menyiapkan konfigurasi, skill, panduan, dan direktori run. |
| `harness develop\|fix\|refactor "TUGAS" --agent AGENT` | Menjalankan workflow bersama untuk fitur, perbaikan, atau refactor. |
| `harness status [ID]` | Menampilkan status run aktif atau run terakhir, atau mengambil status berdasarkan ID. |
| `harness usage [ID]` | Menampilkan token, biaya yang tersedia, sesi, durasi, dan jumlah retry. `null` berarti metrik tidak tersedia. |
| `harness pause [ID]` | Meminta jeda setelah fase berjalan mencapai checkpoint. |
| `harness resume [ID] [--approve]` | Melanjutkan run. `--approve` menyetujui checkpoint yang menunggu. |
| `harness cancel [ID]` | Membatalkan run dan membuat laporan dari hasil yang tercatat. |
| `harness report [ID]` | Membaca laporan dan hasil gate. |
| `harness test` | Menjalankan quality gate aplikasi secara langsung. |

Gunakan `--approve-before implementation` atau ulangi opsi dengan nama fase lain yang tercantum pada `--dry-run`. Opsi `--retries` menetapkan batas retry, default tiga untuk masing-masing loop. `--timeout` menetapkan batas detik dari awal run, termasuk waktu jeda. Jika tidak diatur, batasnya 3.600 detik (satu jam). Gunakan `--max-cost` untuk provider yang melaporkan biaya USD. Batas biaya dicek terhadap metrik yang tersedia, dan permintaan yang sedang berjalan dapat melewatinya. Gunakan `--allow-dirty` jika ingin menjalankan agent di working tree yang sudah berisi perubahan lokal.

## Konfigurasi model

Setiap agent dapat memakai model berbeda untuk perencanaan (`reasoning`) dan pelaksanaan (`execution`). Codex menyediakan model bawaan untuk kedua peran. Untuk OpenCode dan Oh My Pi, isi kedua peran di konfigurasi proyek, konfigurasi global, atau gabungan keduanya sebelum menjalankan tugas.

Edit JSON di `.harness/config.json` setelah `init`. Pertahankan field yang dibuat setup dan tambahkan objek `models`. `~/.config/i02-harness/config.json` menyediakan default global. Bila ditetapkan, `XDG_CONFIG_HOME` mengubah direktori konfigurasi global dan `I02_HARNESS_CONFIG` mengubah path file global secara langsung.

```json
{
  "models": {
    "codex": {
      "reasoning": { "model": "gpt-6.2-sol", "effort": "medium" },
      "execution": { "model": "gpt-6-luna", "effort": "medium" }
    },
    "opencode": {
      "reasoning": { "model": "provider/model-id", "variant": "supported-variant" },
      "execution": { "model": "provider/model-id" }
    },
    "omp": {
      "reasoning": { "model": "provider/model-id", "effort": "medium" },
      "execution": { "model": "provider/model-id" }
    }
  }
}
```

Ganti `provider/model-id` dan `supported-variant` dengan ID yang tersedia di agent dan akunmu. Hapus `variant` atau `effort` jika model tidak mendukungnya. OpenCode memakai opsi model `provider/model#variant` dan memvalidasi varian saat resolusi model pada CLI. OMP memvalidasi `effort` terhadap katalog model yang tersedia. Codex memeriksa katalog lokal melalui app-server. Ketersediaan di katalog tidak menjamin akses inferensi pada akun. Harness meminta ID model secara eksplisit dan gagal jika CLI tidak bisa menjalankannya.

Konfigurasi proyek mengganti seluruh pengaturan untuk peran yang ditentukan. Bila proyek hanya mengganti `models.omp.execution`, peran reasoning tetap diambil dari default global. `--dry-run` membaca konfigurasi tanpa menghubungi provider. Run menyimpan kedua model yang telah dipilih, sehingga perubahan konfigurasi hanya berlaku untuk run berikutnya.

Untuk OMP, atur daftar server MCP yang sudah terpasang lewat `workflow.mcp` per fase eksekusi, misalnya `{"testing":["browser"]}`. Fase planning tidak menerima opsi tersebut.

## Pilihan skill

Untuk `install.py`, `--all` memilih semua entri `general` di katalog. Gunakan `--skill NAME` berulang untuk memilih subset. Dalam mode noninteraktif, sertakan `--agent`. Tanpa opsi skill, installer memilih seluruh entri `general`.

- `--stack STACK` memilih satu profil framework. Opsi ini dapat diulang. Pilihan eksplisit menggantikan deteksi otomatis. Pada `install_skills.py --project`, memilih stack saja memasang skill utama profil tersebut. Gunakan `--all` untuk menyertakan skill opsional yang tersedia.
- `--skill NAME` memilih skill berdasarkan nama di [katalog](../scripts/skills-catalog.json) dan dapat diulang. Setup proyek menerima skill dari profil aktif. `install_skills.py --project` dapat memilih skill framework berdasarkan nama; scope global memilih skill umum.
- `--all` memasang semua skill dari profil aktif pada scope proyek. Pada instalasi global, opsi ini memilih seluruh bagian `general`.
- `setup_project.py` memerlukan `--all` atau setidaknya satu `--skill NAME` saat dijalankan secara noninteraktif.
- `--dry-run` menampilkan pratinjau tanpa memasang skill. Pada setup proyek, keluaran menunjukkan profil serta tujuan instruksi dan konfigurasi.

### Profil framework

| Profil | Pemicu otomatis pada setup | Skill yang dipilih |
| --- | --- | --- |
| `laravel` | `laravel/framework` di `composer.json` | 14 skill resmi Laravel Boost yang dipatok di katalog |
| `nextjs` | `next` di `package.json` | Enam workflow skill Next.js resmi |
| `expo` | `expo` di `package.json` | 23 skill resmi Expo/EAS |

Setup membaca `require` dan `require-dev` untuk Composer serta `dependencies`, `devDependencies`, `peerDependencies`, dan `optionalDependencies` untuk Node. File konfigurasi Next.js atau Expo dan file `artisan` Laravel juga dapat memicu deteksi. Manifest dibaca langsung dari direktori target dan beberapa profil bisa cocok sekaligus. Nama skill framework tersedia di katalog dan pada daftar di bawah. Daftar upstream dapat berubah saat pin commit diperbarui. Lihat [contoh monorepo](panduan-penggunaan.md#atur-monorepo) untuk memilih scope.

Jika tidak ada framework yang terdeteksi, tentukan profil dengan `--stack`. Jika beberapa profil terdeteksi, semuanya digunakan kecuali kamu menentukan pilihan lewat `--stack`. Jika beberapa profil aktif, setup menggabungkan bagian framework sesuai urutan katalog dan menautkan skill yang dipilih dalam satu `AGENTS.md` baru.

Daftar yang ditampilkan bersumber dari katalog versi-patok: Laravel (`laravel-best-practices`, `fluxui-development`, `folio-routing`, `infer-conventions`, `inertia-react-development`, `inertia-svelte-development`, `inertia-vue-development`, `livewire-development`, `mcp-development`, `pennant-development`, `pest-testing`, `tailwindcss-development`, `volt-development`, `wayfinder-development`); Next.js (`next-dev-loop`, `next-bundle-optimizer`, `next-cache-components-adoption`, `next-cache-components-optimizer`, `next-partial-prefetching-adoption`, `next-partial-prefetching-optimizer`); Expo dan EAS (`expo-animation`, `expo-app-clip`, `expo-brownfield`, `expo-data-fetching`, `expo-design-system`, `expo-dev-client`, `expo-dom`, `expo-examples`, `expo-module`, `expo-native-ui`, `expo-overview`, `expo-project-structure`, `expo-router`, `expo-ui`, `expo-upgrade`, `expo-web-to-native`, `eas-app-stores`, `eas-hosting`, `eas-observe`, `eas-simulator`, `eas-update`, `eas-update-insights`, `eas-workflows`).

## Lokasi penyimpanan lintas-agent

| Scope | Skill | Manifest |
| --- | --- | --- |
| Global | `~/.agents/skills/` | `~/.agents/.i02-harness/manifest.json` |
| Proyek | `PATH/.agents/skills/` | `PATH/.agents/.i02-harness/manifest.json` |

`I02_AGENTS_DIR` mengganti direktori dasar scope global. Parent dari direktori kustom harus sudah ada. Setiap paket yang dikelola menyimpan asal dan inventaris file di `.i02-harness.json` dalam direktori skill. Manifest scope mencatat nama skill yang pernah dipilih untuk diperiksa dan diperbarui.

## Validasi aplikasi

Validator mencari pemeriksaan yang sudah disediakan aplikasi. Ia tidak membuat perintah lint, tes, atau build baru.

Jalankan dari root aplikasi setelah memeriksa isi script proyek. Perintah proyek, seperti tes dan build, bisa menulis file atau memakai layanan yang dikonfigurasi oleh aplikasi.

- **Node.** Validator memilih npm, pnpm, Yarn, atau Bun dari `packageManager` di `package.json`. Jika field itu kosong, validator memakai lockfile dengan urutan pnpm, Yarn, npm, lalu Bun. Validator menjalankan script `lint`, `typecheck`, `test`, dan `build` yang didefinisikan.
- **PHP.** Validator menjalankan script Composer `lint`, `typecheck`, dan `test` yang didefinisikan. Jika script `test` absen, validator menjalankan `php artisan test` saat `artisan` dan `vendor/autoload.php` tersedia.
- **Profil.** Validator menggunakan profil di `.harness/config.json` atau mendeteksi profil dari katalog jika proyek belum diinisialisasi. Pada proyek campuran, jalur Node dan Laravel masing-masing berjalan satu kali jika aktif.
- **Hasil.** `SKIP` menandai pemeriksaan yang belum dikonfigurasi. `FAIL` menandai perintah yang gagal dan `BLOCKED` menandai kendala konfigurasi, alat yang tidak tersedia, atau kondisi ketika tidak ada pemeriksaan yang berjalan. `validate.py --json` menulis hasil terstruktur ke stdout dan log ke stderr.

Untuk run otomatis, `gates.required` dan `gates.optional` adalah daftar nama gate, misalnya `["node:test", "node:build"]`. Skrip yang ditemukan dianggap wajib, kecuali tercantum sebagai opsional. Nama gate wajib yang disepakati saat preflight dipertahankan selama run. Expo juga memeriksa skrip `expo:doctor` dan `expo:validate` jika tersedia. Output setiap gate merekam exit code ketika perintah dijalankan.
