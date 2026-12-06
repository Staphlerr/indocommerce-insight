# Transaction Lab

Dashboard transaksi finansial dan lab eksperimen CockroachDB untuk proyek Basis Data Lanjut, Universitas Indonesia.

## Setup lokal

Panduan ini menggunakan **Windows PowerShell**. Django berjalan di laptop, sedangkan database `transactions` menggunakan cluster CockroachDB tim melalui SSH. Dataset pada tabel `users`, `cards`, dan `transactions` sudah tersedia di cluster tersebut.

### 1. Siapkan repo dan dependensi

Prasyarat:

- Git dan Python 3.11 atau lebih baru. Contoh di bawah menggunakan Python 3.12.
- Node.js dan npm.
- Docker Desktop dengan Linux containers, dalam keadaan berjalan.
- OpenSSH client serta akses cluster tim: username/password SSH dan path prefix wstunnel. Minta kredensial ini ke anggota tim.

Clone repository, lalu masuk ke folder project:

```powershell
git clone https://github.com/Staphlerr/indocommerce-insight.git
cd indocommerce-insight
```

Buat virtual environment dan instal dependensi:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-db.txt
npm ci
npm run build:css
```

Jika aktivasi virtual environment diblokir PowerShell, izinkan untuk sesi terminal ini saja, lalu ulangi aktivasi:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### 2. Siapkan konfigurasi lokal

Buat `.env` jika belum ada:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Isi pengaturan database berikut di `.env`:

```dotenv
COCKROACH_DATABASE_URL=postgresql://root@127.0.0.1:26257/transactions?sslmode=disable
COCKROACH_ALLOW_INSECURE_LOCAL=true
COCKROACH_LAB_RUNNER_ENABLED=true
```

Konfigurasi ini untuk cluster pengembangan tim yang menggunakan `--insecure`, diakses melalui tunnel lokal. Nama database harus `transactions`. Pengaturan Django lainnya dapat mengikuti `.env.example`. `.env` diabaikan Git; jangan masukkan password atau path prefix tim ke source code.

### 3. Terminal A: jalankan wstunnel

Buka terminal di folder project. Dengan Docker Desktop sudah berjalan, jalankan:

```powershell
$teamPathPrefix = Read-Host 'Path prefix wstunnel tim'
docker run --rm -it -p 127.0.0.1:2222:2222 ghcr.io/erebe/wstunnel:latest /home/app/wstunnel client -P $teamPathPrefix -L tcp://0.0.0.0:2222:192.168.1.2:22 wss://ssh.banjut.warokponorogo.id
```

Masukkan path prefix yang diberikan tim. **Biarkan terminal ini tetap terbuka.** Wstunnel menyediakan akses SSH melalui `localhost:2222`.

### 4. Terminal B: buka tunnel SQL

Buka terminal kedua di folder project:

```powershell
.\scripts\connect_cockroach.ps1
```

Password SSH diminta **dua kali**: pertama untuk membuat relay dan membaca port server yang dialokasikan, kedua untuk membuka forwarding SQL. Karakter password tidak ditampilkan saat diketik.

Tunggu pesan **`RELAY READY`**, lalu biarkan terminal ini tetap terbuka. Setelah pesan tersebut, terminal yang diam berarti sesi tunnel masih berjalan.

Script meneruskan `127.0.0.1:26257` laptop ke relay sementara di server. Port relay server dipilih otomatis; tidak perlu menentukan `-RemotePort`. Run pertama dapat mengunduh image relay. Default target-nya `cockroach1` pada jaringan Podman `cockroachdb_default`.

### 5. Terminal C: cek database dan jalankan aplikasi

Buka terminal ketiga di folder project dan aktifkan virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py check_cockroach --tables
```

Pastikan hasilnya menunjukkan `Connected to CockroachDB`, database `transactions`, serta tabel sumber `users`, `cards`, dan `transactions`.

Inisialisasi Cockroach Lab, lalu jalankan Django:

```powershell
python manage.py init_cockroach_lab
python manage.py runserver
```

Buka:

- Dashboard: <http://127.0.0.1:8000/>
- Daftar transaksi: <http://127.0.0.1:8000/transactions/>
- Cockroach Lab: <http://127.0.0.1:8000/lab/>

`init_cockroach_lab` menjalankan migration app `cockroach_lab`, membuat tabel `lab_*`, dan menyiapkan empat akun simulasi dengan saldo awal masing-masing 1.000 kredit. Perintah ini dapat diulang tanpa mereset saldo yang sudah ada. Tidak perlu menjalankan `makemigrations`; file migration sudah tersedia di repo.

Tabel sumber dipetakan dengan `managed=False` dan tidak diubah oleh inisialisasi lab. Pembacaan dataset saja tidak memerlukan migration terhadap tabel sumber.

| Terminal | Fungsi | Selama aplikasi dipakai |
|---|---|---|
| A | Docker wstunnel, akses SSH lokal pada port `2222` | Tetap berjalan |
| B | Tunnel SQL lokal pada port `26257` | Tetap berjalan |
| C | Django development server pada port `8000` | Tetap berjalan |

Untuk penggunaan berikutnya, cukup jalankan kembali terminal A, B, dan C. Instalasi dependensi dan inisialisasi akun tidak perlu diulang setiap kali membuka aplikasi. Jalankan `npm run build:css` setelah mengubah template/CSS; `npm run watch:css` dapat digunakan selama pengembangan frontend.

## Halaman dan fitur

| Halaman | Fungsi |
|---|---|
| `/` | Ringkasan window transaksi yang sedang dimuat |
| `/transactions/` | Detail transaksi dengan navigasi berdasarkan ID |
| `/analytics/amounts/` | Nominal transaksi dan aktivitas merchant |
| `/analytics/cards/` | Distribusi merek kartu dan kanal pembayaran |
| `/lab/` | Transfer simulasi, rollback setelah debit, replay request ID, dan ledger |
| `/lab/workloads/` | Konfigurasi eksperimen concurrency atau pengamatan node failure |
| `/lab/runs/<id>/` | Status run, retry, latensi, hasil request, pemeriksaan saldo, dan timeline operator |
| `/lab/cluster/` | Metadata node, range, leaseholder, dan voting replicas |
| `/lab/queries/` | Sampel query, EXPLAIN ANALYZE, dan index pada salinan data lab |
| `/lab/history/` | Perbandingan saldo saat ini dengan snapshot historis |

Dashboard membaca window 100, 500, atau 1.000 baris, diurutkan berdasarkan ID terbesar. Semua metrik berlaku untuk window tersebut. ID terbesar tidak selalu berarti tanggal terbaru. Nominal mempertahankan tanda dan satuan sumber; skema tidak menyediakan kolom mata uang. Kolom `errors` yang kosong tidak dianggap sebagai bukti pembayaran sukses atau bebas fraud.

Nomor kartu, CVV, dan alamat lengkap tidak dipetakan atau diambil oleh query dashboard. Jika koneksi live gagal, aplikasi menampilkan error tanpa mengganti angkanya dengan data demo.

## Menjalankan eksperimen

### Transfer, rollback, dan request duplikat

1. Buka `/lab/`, pilih akun pengirim dan penerima, lalu masukkan nominal.
2. Jalankan transfer dan periksa saldo serta ledger.
3. Kirim ulang request ID yang sama untuk memeriksa pencegahan debit ganda. Gunakan **New request ID** saat mengganti payload transfer.
4. Dengan request baru, aktifkan **Abort after debit**. Saldo dan ledger transfer harus kembali ke keadaan sebelum request, sementara attempt rollback tetap tercatat.

Transfer simulasi memakai transaksi `SERIALIZABLE` pada CockroachDB. Aplikasi mengulang seluruh transaksi hanya untuk SQLSTATE `40001`, dengan batas retry dan backoff. Putus koneksi atau `40003` dapat menghasilkan status `UNKNOWN`; periksa ledger menggunakan request ID yang sama untuk memastikan hasil commit.

### Concurrency

Buka `/lab/workloads/`, pilih **Concurrent transfers**, lalu tentukan worker dan jumlah request. Batasnya 12 worker dan 200 request per run. Worker mentransfer satu kredit dalam arah bergantian pada pasangan akun yang sama.

Periksa commit, penolakan, retry, p95 latency, dan total saldo sebelum/sesudah run. Retry yang ditampilkan adalah retry yang terlihat oleh aplikasi. Latensi mencakup aplikasi, jaringan, dan SSH tunnel.

Runner berada di proses Django dan mengizinkan satu run aktif per proses. Hindari restart server atau edit kode yang memicu autoreload ketika eksperimen berjalan. Jika proses berhenti, run dapat tertinggal sebagai `RUNNING`, lalu ditampilkan `STALE` setelah heartbeat cukup lama tidak diperbarui. Set `COCKROACH_LAB_RUNNER_ENABLED=false` jika runner ingin dinonaktifkan.

### Node failure dan recovery

Untuk menguji kegagalan gateway, gunakan tunnel load-balanced. Tutup **terminal B saja** dengan Ctrl+C, biarkan terminal A tetap berjalan, lalu jalankan kembali terminal B:

```powershell
.\scripts\connect_cockroach.ps1 -LoadBalance
```

Opsi ini membuat HAProxy sementara untuk `cockroach1` sampai `cockroach7`, menggunakan readiness check `/health?ready=1` pada port HTTP `8080`. Jika nama atau port node berbeda, sesuaikan `scripts/haproxy-lab.cfg` sebelum memulai relay.

1. Periksa kondisi cluster dan voting replicas di `/lab/cluster/`.
2. Mulai **Failure observation** di halaman Workloads, misalnya 60 detik dengan 4 worker.
3. Dari terminal lokal lain, periksa container yang dipilih, hentikan, lalu hidupkan kembali:

```powershell
.\scripts\lab-node.ps1 -Action Status -Node cockroach3
.\scripts\lab-node.ps1 -Action Stop -Node cockroach3
.\scripts\lab-node.ps1 -Action Start -Node cockroach3
```

Tambahkan `-Abrupt` pada aksi Stop untuk menggunakan SIGKILL. Aksi node dilakukan eksplisit melalui script dan tidak menghapus container atau volume. Catat waktunya sebagai observasi operator pada halaman run, lalu cocokkan dengan status cluster, hasil request, dan saldo. Anotasi tidak mengeksekusi atau membuktikan keberhasilan aksi node.

Fault tolerance bergantung pada quorum voting replicas setiap range. Beberapa container pada satu host menguji kegagalan proses, bukan kegagalan host fisik atau region. HAProxy mengarahkan koneksi baru; transaksi yang koneksinya terputus tetap memerlukan penanganan hasil. Jika IP container berubah, restart relay.

### Query plan dan historical reads

Di `/lab/queries/`, jalankan **Prepare sample** untuk menyalin maksimal 50.000 baris terpilih ke `lab_query_rows`. Jalankan EXPLAIN ANALYZE sebelum membuat index, klik **Create lab index**, lalu ulangi query dengan client yang sama. Index hanya dibuat pada salinan lab. Bandingkan ukuran sampel dan kondisi cache yang sama, serta ulangi pengukuran.

Di `/lab/history/`, pilih snapshot 10, 30, 60, atau 300 detik sebelumnya. Timestamp harus setelah tabel dibuat dan masih berada dalam GC retention window. Historical read tidak mengubah atau me-restore saldo.

## Troubleshooting

| Masalah | Pemeriksaan |
|---|---|
| Docker tidak dapat terhubung ke engine | Pastikan Docker Desktop berjalan dengan Linux containers |
| SSH `localhost:2222` menolak koneksi | Periksa terminal A dan log wstunnel; pastikan path prefix benar |
| Terminal B diam pada prompt password | Ketik password dan Enter; karakternya tidak ditampilkan. Ada dua kali login |
| Terminal B diam setelah `RELAY READY` | Kondisi normal; tunnel perlu tetap berjalan |
| Port SQL lokal sudah dipakai | Tutup tunnel lama atau gunakan `-LocalPort 26260`, lalu samakan port pada URL `.env` |
| Database masih menunjuk nama lama | Periksa `.env` dan environment terminal; environment proses mengalahkan isi `.env`. Restart Django setelah konfigurasi berubah |
| Halaman lab meminta inisialisasi | Jalankan `python manage.py init_cockroach_lab` setelah tunnel siap |
| Snapshot historis gagal | Pilih waktu yang lebih baru dari pembuatan tabel dan masih dalam GC retention; periksa koneksi |
| Run ditampilkan `STALE` | Runner mungkin berhenti atau kehilangan akses database; periksa server dan request ID yang belum pasti |

Diagnosis koneksi SQL:

```powershell
python manage.py check_cockroach --tables --diagnose
```

Diagnosis SSH:

```powershell
ssh -4 -vv -p 2222 banjut@localhost
```

Chart.js dimuat melalui CDN. Jika grafik tidak muncul, periksa akses internet browser. Tabel dan form tidak bergantung pada CDN tersebut.

## Pengujian

```powershell
python manage.py check
python manage.py test --settings=config.test_settings
```

Tes memakai SQLite sementara dan fixture lokal, tanpa membuka atau menulis database tim. Cakupannya meliputi pembacaan finansial, pagination, transfer atomik, rollback, idempotency, penanganan retry/unknown outcome, tampilan, serta validasi input. Script SSH juga dapat diperiksa secara lokal dengan koneksi tiruan.

Perilaku distributed retry, quorum, failover HAProxy, metadata cluster, dan historical reads tetap perlu diverifikasi langsung pada CockroachDB. Hasil tes SQLite tidak digunakan sebagai bukti bahwa eksperimen terdistribusi sudah berhasil.

## Struktur utama repo

| Lokasi | Isi |
|---|---|
| `config/` | Konfigurasi Django, database, dan lingkungan tes |
| `dashboard/`, `analytics/`, `transactions/` | Halaman dataset, model unmanaged, dan query pembacaan |
| `cockroach_lab/` | Model, migration, transaksi simulasi, runner, inspeksi, dan tes |
| `templates/` | Halaman dashboard dan Cockroach Lab |
| `static/` | CSS dan JavaScript |
| `scripts/connect_cockroach.ps1` | Tunnel SQL dan opsi load balancer |
| `scripts/cockroach_relay.sh` | Pengelolaan relay sementara pada server |
| `scripts/haproxy-lab.cfg` | Backend SQL dan readiness check HAProxy |
| `scripts/lab-node.ps1` | Aksi status/stop/start container untuk eksperimen |
| `.env.example` | Contoh konfigurasi tanpa kredensial tim |
