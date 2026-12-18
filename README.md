# ipd-its

Script Python untuk mengisi kuesioner evaluasi mata kuliah (IPM) dan dosen (IPD) di [SIAKAD ITS](https://akademik.its.ac.id/ipd_kuesionermk.php). Nilai dan komentar kamu tulis sendiri di file YAML, lalu script yang mengirimnya.

Ini proyek pribadi, bukan alat resmi ITS.

## Kebutuhan

- Linux dengan Google Chrome terpasang di lokasi bawaan (`~/.config/google-chrome`)
- Keyring Secret Service, misalnya GNOME Keyring
- Python 3 (dites dengan 3.14)

```bash
git clone https://github.com/manoedinata/ipd-its.git
cd ipd-its
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Script memakai Chrome yang sudah ada, jadi `playwright install` tidak perlu.

## Login

Login ke SIAKAD lewat Chrome seperti biasa sampai tabel di halaman kuesioner tampil. Script memakai sesi itu dan berjalan tanpa membuka jendela.

Profil Chrome yang dipakai adalah `Default`. Kalau kamu login di profil lain, ubah `PROFIL` di `ipd.py` (misalnya `"Profile 2"`). Nama foldernya ada di baris "Profile Path" pada `chrome://version`.

## Pemakaian

1. Lihat status semua kuesioner:

   ```bash
   ./ipd.py list
   ```

2. Buat file nilai untuk kuesioner yang belum terisi. File yang sudah ada tidak ditimpa.

   ```bash
   ./ipd.py sync
   ```

   ```
   matkul/<nama-matkul>/nilai.yaml                 kuesioner mata kuliah
   matkul/<nama-matkul>/<nama-dosen>/nilai.yaml    kuesioner dosen
   ```

3. Isi setiap `nilai.yaml`. Ganti `null` dengan 1 sampai 4 (1 = Kurang, 2 = Cukup, 3 = Baik, 4 = Sangat Baik). Komentar wajib diisi, maksimal 1000 karakter. Jangan ubah teks `tanya`.

   ```yaml
   periode: 2026-1
   penilaian:
   - tanya: Apakah Rencana Pembelajaran (RP) dijelaskan di awal perkuliahan ...
     nilai: 4
   komentar: "Materinya jelas dan relevan."
   ```

4. Kirim:

   ```bash
   ./ipd.py isi semua                     # mata kuliah, lalu dosennya
   ./ipd.py isi mk                        # mata kuliah saja
   ./ipd.py isi dosen                     # dosen saja
   ./ipd.py isi semua --matkul "Web"      # hanya matkul yang namanya memuat "Web"
   ```

   Script menampilkan ringkasan dan baru mengirim setelah kamu mengetik `ya`. File yang belum lengkap dilewati. Kuesioner dosen baru bisa dikirim setelah kuesioner mata kuliahnya terisi.

## Perhatian

- **Kuesioner yang sudah dikirim tidak bisa diubah.** Coba satu mata kuliah dulu dengan `--matkul`.
- **Jangan buka halaman kuesioner di Chrome saat `isi` berjalan.** Situs menyimpan mata kuliah yang dipilih di sesi yang sama, jadi nilai bisa masuk ke mata kuliah yang salah.
- Script membaca cookie Chrome untuk `akademik.its.ac.id` saja. Nilainya hanya dikirim ke situs itu, dan tidak dicetak atau disimpan.
- Folder `matkul/` masuk `.gitignore` supaya penilaianmu tidak ikut ter-commit.

## Kalau gagal

| Pesan | Solusi |
| --- | --- |
| `Sesi SIAKAD habis` | Buka halaman kuesioner di Chrome sampai tabelnya tampil, tunggu 30 detik, lalu ulangi. |
| `Keyring terkunci` | Buka kunci keyring, lalu ulangi. |
| `Pertanyaan di situs berbeda` | Isi kuesioner berubah. Sesuaikan `ipd_its/pertanyaan.py`, hapus `nilai.yaml` yang lama, lalu jalankan `sync` lagi. |
| `situs masih menandai belum` | Cek statusnya di SIAKAD sebelum mencoba lagi. |

## Struktur kode

| File | Isi |
| --- | --- |
| `ipd.py` | Argumen baris perintah dan pengaturan `PROFIL` |
| `ipd_its/aplikasi.py` | `Aplikasi`: perintah `list`, `sync`, dan `isi` |
| `ipd_its/situs.py` | `Siakad`: membaca status dan mengirim form |
| `ipd_its/berkas.py` | `FolderNilai`: membuat dan memvalidasi `nilai.yaml` |
| `ipd_its/cookie.py` | `CookieChrome`: mengambil sesi dari Chrome |
| `ipd_its/model.py` | `MataKuliah`, `Kuesioner`, dan galat `Gagal` |
| `ipd_its/pertanyaan.py` | Teks pertanyaan kuesioner |

## Tes

```bash
python3 test_ipd.py
```

Tes berjalan terhadap situs tiruan. Tidak ada data yang dikirim ke ITS.
