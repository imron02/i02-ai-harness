# Pemeliharaan dan pemecahan masalah

Halaman ini membantu kamu memperbarui skill, memahami pesan pemeriksaan, dan melanjutkan workflow yang terhenti.

Tetapkan `HARNESS_DIR="/path/ke/i02-ai-harness"` di terminal dengan path checkout yang kamu pakai. Ganti path aplikasi dan ID pada contoh dengan nilai yang sesuai.

## Perbarui skill

Gunakan checkout harness yang ingin kamu jadikan sumber pembaruan. Skill mengikuti commit dan direktori upstream yang ditentukan di [katalog](../scripts/skills-catalog.json). Jika ingin memakai versi katalog yang lebih baru, perbarui checkout harness sebelum menjalankan skrip.

```bash
python3.15 "$HARNESS_DIR/scripts/update.py" --global --agent codex --dry-run
python3.15 "$HARNESS_DIR/scripts/update.py" --global --agent codex
python3.15 "$HARNESS_DIR/scripts/update.py" --project "/path/ke/aplikasi" --agent codex --dry-run
python3.15 "$HARNESS_DIR/scripts/update.py" --project "/path/ke/aplikasi" --agent codex
```

Pembaruan memakai daftar skill yang tercatat dalam manifest masing-masing scope. Untuk menerapkan profil dari dependensi yang baru ditambahkan, jalankan ulang `setup_project.py` pada aplikasi. Untuk memilih skill tambahan, gunakan `install_skills.py`. Pilihan baru ditambahkan ke daftar yang sudah tercatat.

## Baca hasil pemeriksaan

Mulai dengan pesan yang muncul di terminal, lalu cari artinya pada tabel berikut.

Gunakan `doctor.py` untuk mengecek instalasi harness pada scope yang bermasalah. Gunakan `validate.py` dari root aplikasi untuk menjalankan lint, typecheck, tes, atau build yang tersedia di aplikasi.

| Pesan | Arti dan tindakan |
| --- | --- |
| `No skill manifest` | Scope belum tercatat untuk jalur lintas-agent. Periksa path dan opsi agent, lalu jalankan `install.py` untuk global atau `setup_project.py` untuk proyek. |
| `MISSING` | Direktori skill yang tercatat belum ada. Jalankan update pada scope terkait. |
| `UPDATE AVAILABLE` | Sumber di checkout atau katalog berbeda dari paket terpasang. Jalankan update untuk mengambil versi dari sumber tersebut. |
| `EXISTING` | Sudah ada skill valid dengan nama yang sama, tanpa metadata pengelolaan harness. Agent dapat memakai salinan tersebut. Kelola pembaruannya dari sumber instalasi yang semula. |
| `MODIFIED` | Paket terkelola berbeda dari inventarisnya atau metadata paket bermasalah. Simpan paket jika berisi perubahan penting. Setelah memindahkan paket lama ke lokasi cadangan, jalankan update untuk memasang salinan baru. |
| `CONFLICT` atau `Unsafe directory` | Struktur di lokasi tujuan tidak sesuai, misalnya ada symlink, jenis file berbeda, atau nama skill tidak cocok. Periksa path yang dilaporkan dan pindahkan entri yang bentrok jika memang perlu menggantinya. |
| `SOURCE REMOVED` | Sumber skill yang pernah dipilih sudah absen dari checkout atau katalog. Tentukan apakah paket perlu dipertahankan sebelum mengubah file pada scope tersebut. |
| `RETIRED` | Skill lokal lama telah dipensiunkan. Doctor dan update melewati skill tersebut dan mempertahankan salinan yang sudah ada. |
| `Agent not found on PATH` | Pastikan CLI agent tersedia di shell yang menjalankan doctor. |
| `Global hook not registered` | Untuk Codex atau OMP, periksa hasil instalasi global RTK lewat `install.py --agent`. Untuk mengecek eksekusi hook, buka sesi agent baru. |

## Pulihkan instalasi yang terputus

Jika doctor melaporkan `INTERRUPTED UPDATE`, jalankan `update.py` untuk scope yang sama. Jika muncul `Skill scope is locked`, periksa apakah proses installer atau update lain masih berjalan. Tunggu proses aktif selesai. Jika proses sudah berhenti dan direktori lock yang dilaporkan kosong, hapus direktori lock tersebut dengan `rmdir`, lalu jalankan update. Biarkan direktori cadangan skill tersedia agar updater bisa memulihkannya. Jika updater meminta kamu mencocokkan cadangan dan tujuan, simpan kedua salinan terlebih dahulu, lalu tinjau perbedaannya.

Jika instalasi berhenti dengan `Unable to fetch`, periksa akses GitHub atau mirror dan commit yang disebut di pesan. Setelah penyebabnya diperbaiki, ulangi perintah yang gagal. Pada instalasi pertama, manifest bisa belum terbentuk sehingga perintah setup atau instalasi awal perlu diulang.

## Lanjutkan workflow yang terhenti

Dari root aplikasi, lihat fase yang tercatat dan baca penyebab run berhenti. Jika lupa ID, jalankan `"$HARNESS_DIR/harness" status` tanpa argumen untuk melihat run aktif atau terbaru.

```bash
"$HARNESS_DIR/harness" status ID
"$HARNESS_DIR/harness" report ID
```

Rencana, laporan, hasil validasi, dan log tersimpan di `.harness/runs/ID/`. Untuk run yang dijeda, gunakan `"$HARNESS_DIR/harness" resume ID`. Jika run berstatus `blocked` atau `failed`, baca penyebabnya di laporan dan mulai run baru setelah masalah diperbaiki. Tugas Codex lama masih dapat diteruskan dengan ID dari `.harness/tasks/`.

Saat menjalankan `resume`, harness memulihkan lock yang ditinggalkan proses yang sudah berhenti. Jika proses fase lama masih hidup, tunggu proses tersebut selesai sebelum mengulang resume. Fase yang sudah mencapai checkpoint tidak dijalankan ulang. Simpan `.harness/` selama run perlu dilanjutkan.

## Gunakan mirror Git lokal

Atur `I02_SKILL_MIRROR` ke direktori yang memiliki repositori Git sesuai format `pemilik/repo`. Contohnya, sumber `expo/skills` akan dicari di `/path/ke/mirror/expo/skills`. Setiap repositori yang diperlukan harus memiliki commit yang dipin di katalog. Contoh setup berikut ditujukan untuk aplikasi Next.js; pilih skill yang sesuai jika aplikasimu memakai framework lain.

```bash
I02_SKILL_MIRROR="/path/ke/mirror" python3.15 "$HARNESS_DIR/scripts/install.py" --agent codex
I02_SKILL_MIRROR="/path/ke/mirror" python3.15 "$HARNESS_DIR/scripts/setup_project.py" "/path/ke/aplikasi" --agent codex --skill next-dev-loop
```

Sertakan variabel tersebut pada update yang perlu mengambil paket upstream. `--dry-run` menampilkan pilihan dan status lokal, sehingga akses ke sumber baru dapat dipastikan saat pemasangan sungguhan.
