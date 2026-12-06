# Finance Explorer — CockroachDB

Project Django sekarang membaca dataset finansial pada database `transactions` melalui CockroachDB. Model memetakan tabel `users`, `cards`, dan `transactions` yang sudah ada (`managed=False`); halaman aplikasi hanya menyediakan pembacaan. Nomor kartu, CVV, serta alamat lengkap tidak dipetakan atau diambil oleh query dashboard.

Saat `COCKROACH_DATABASE_URL` terisi, halaman Overview, Amounts & merchants (`/analytics/amounts/`), Cards & channels (`/analytics/cards/`), dan Transactions memakai query database asli. Route lama `/analytics/sales/` dan `/analytics/shipping/` tetap tersedia. Tanpa URL database, preview demo IndoCommerce lama tetap dapat dibuka secara offline. Kegagalan koneksi live menghasilkan halaman 503, tanpa mengganti angkanya dengan demo.

Pembacaan awal dibatasi ke 100, 500, atau 1.000 baris dengan ID transaksi terbesar. Link **Older IDs** menggunakan cursor primary key, tanpa `OFFSET` atau menghitung seluruh dataset. Semua metrik dan grafik hanya berlaku untuk window yang dimuat; urutan ID tidak diasumsikan sama dengan tanggal. Nominal mempertahankan tanda positif/negatif dan satuan sumber (skema tidak memuat kolom mata uang). `errors` kosong tidak dianggap bukti pembayaran sukses atau tidak adanya fraud.

Setelah tunnel aktif dan `.env` menunjuk database `transactions`, jalankan:

```powershell
python manage.py check_cockroach --tables
npm run build:css
python manage.py runserver
```

Buka <http://127.0.0.1:8000/>. Integrasi query telah diuji dengan fixture SQLite terisolasi; hasil langsung di cluster tim masih perlu diverifikasi melalui tunnel pengguna. Tidak diperlukan migrasi untuk membaca ketiga tabel tersebut. View spasial dari `inspectdb` bukan tabel bisnis dan tidak dimodelkan.

Pipeline ETL di bawah merupakan pipeline e-commerce sebelumnya, untuk `categories`, `orders`, dan `order_items`. Jangan gunakan loader itu untuk memasukkan data ke tabel finansial; penyesuaian ingestion dan tabel simulasi saldo belum diimplementasikan. Dataset riwayat ini tidak memiliki kolom saldo akun.

## Persiapan di Windows PowerShell

Butuh Python 3.11+ dan Node.js/npm untuk build Tailwind. Contoh dengan Python 3.12:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
npm install
npm run build:css
python manage.py check
python manage.py runserver
```

Buka <http://127.0.0.1:8000/>. `npm run watch:css` hanya diperlukan saat mengedit template/CSS. Chart.js memakai CDN versi tetap, sehingga grafik membutuhkan internet di browser; halaman dan tabel tetap tampil tanpa CDN.

## Data RAW_PUBLIC

Unduh sendiri 24 file `.xlsx` bulanan dari direktori [RAW_PUBLIC sumber dataset](https://github.com/BakiTacos/Indonesia-Ecommerce-Sales-Shipping-Data-2023-2025/tree/main/RAW_PUBLIC), lalu letakkan langsung di `data/raw/`. Jangan campur dengan versi `CLEAN`. File mentah, hasil proses, laporan, dan log diabaikan Git. Pipeline membaca tiap workbook sekali, lalu menggunakan baris hasil ekstraksi bersama untuk ketiga modul.

Untuk melihat profil data sebelum ETL:

```powershell
python pipeline/explore_dataset.py
Get-Content reports/dataset_profile.md
```

## Jalankan ETL lokal

```powershell
python -m pipeline.run_etl
python -m pipeline.run_etl --input-dir data/raw --output-dir data/processed
python -m pipeline.run_etl --validate-only
```

Urutan modul: **categories → orders → order_items**. Hasil final:

```text
data/processed/categories.csv
data/processed/orders.csv
data/processed/order_items.csv
logs/etl.log
reports/etl_report.md
reports/etl_validation.json
```

CSV memakai UUID kanonis, timestamp `YYYY-MM-DD HH:MM:SS`, nilai `Decimal` dengan dua digit desimal, dan sel kosong untuk SQL `NULL`. File CSV dibuat di staging sementara dan baru mengganti output final setelah pemeriksaan relasi lulus. Jika input/validasi kritis gagal, perintah keluar dengan kode nonzero dan CSV dari run sebelumnya tetap ada. `--validate-only` menulis laporan dan log tanpa mengganti CSV final.

### Aturan transformasi

- **Kategori:** spasi di awal/akhir dan spasi berulang dibersihkan; kapitalisasi dan ejaan dipertahankan. Kategori kosong ditolak untuk item terkait. UUID kategori berasal dari nama yang sudah dinormalisasi, sehingga stabil di run berikutnya.
- **Pesanan:** satu `order_id` menghasilkan paling banyak satu baris `orders`. Tanggal ISO dibaca sebagai timestamp; status dan beberapa metode pembayaran yang dikenal dipetakan secara eksplisit; kota/provinsi dijadikan huruf besar. Nilai order-level yang bertentangan antarbaris membuat seluruh order dan item terkait dikarantina. Nominal pembayaran tidak pernah dijumlahkan dari baris item.
- **Rupiah:** `45.200`, `96.445`, dan `1.141.000` pada kolom pembayaran ditafsirkan sebagai pengelompokan ribuan; angka bulat Excel dipertahankan sesuai nilainya. Bentuk seperti `7.5` dianggap ambigu dan menjadi `NULL` dengan lokasi sumber di laporan. Nilai nonzero numerik pada kolom diskon/ongkir juga menjadi `NULL` karena satuannya (rupiah atau ribuan rupiah) belum terverifikasi. Nilai nol tetap nol. Tidak ada perkalian 1.000 otomatis.
- **Item:** setiap baris valid dipertahankan, termasuk baris yang tampak duplikat, dengan `item_id` deterministik dari nama file dan nomor baris Excel. Quantity/retur harus integer tidak negatif, dan retur tidak boleh melebihi quantity. Berat dengan satuan eksplisit `gr`/`kg` dikonversi ke gram. Untuk order dengan beberapa baris, `Total Berat` tidak dimasukkan sebagai berat item karena bisa merupakan berat tingkat pesanan yang berulang.
- **Missing values:** kolom inti `order_id`, `product_category`, `Jumlah`, dan `Total Pembayaran` wajib ada pada setiap worksheet berisi data. Sel opsional kosong menjadi `NULL` dan dihitung di laporan. Dua file RAW_PUBLIC lokal yang diperiksa tidak memiliki kolom `Waktu Pesanan Dibuat`; tanggal untuk pesanan tersebut dibiarkan `NULL`. Workbook dengan beberapa worksheet berisi data dihentikan karena kunci target `(source_file, source_row)` tidak dapat membedakan baris dari dua sheet.

Masalah per baris, termasuk nilai mentah dari kolom ETL yang ambigu, dicatat di `etl_validation.json`; ringkasannya ada di `etl_report.md`. Kolom lain dari sumber, yang mungkin berisi data pribadi, tidak disalin ke output atau laporan. Status `WARNING` berarti CSV valid dapat dihasilkan tetapi ada nilai yang ditahan atau baris yang dikarantina.

## Hubungkan Django ke CockroachDB

Backend menggunakan `django-cockroachdb` 5.2.x untuk Django 5.2.x, sesuai [petunjuk resmi backend](https://github.com/cockroachdb/django-cockroachdb). Instal dependensi:

```powershell
python -m pip install -r requirements-db.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Isi `COCKROACH_DATABASE_URL` di `.env` dengan connection string cluster tim. Nama database pada URL harus sudah ada; gunakan `employees`, `transactions`, atau database proyek yang disepakati. Koneksi ini belum memetakan tabel dataset tersebut ke dashboard.

```dotenv
COCKROACH_DATABASE_URL=postgresql://USER:PASSWORD@HOST:26257/transactions?sslmode=verify-full&sslrootcert=C:/certs/ca.crt
COCKROACH_ALLOW_INSECURE_LOCAL=false
```

Gunakan URL dari dialog Connect cluster untuk Cloud. Sesuaikan sertifikat CA dan, jika diperlukan, tambahkan `sslcert` serta `sslkey`. Karakter khusus dalam username/password/path harus di-percent-encode. `.env` tidak masuk Git; environment proses mengalahkan nilainya. Parameter `sslmode=verify-full` wajib untuk host remote.

Untuk cluster pengembangan `--insecure`, gunakan koneksi lokal atau SSH tunnel yang sudah tersedia. Contoh `.env` setelah port cluster diteruskan ke loopback laptop:

```dotenv
COCKROACH_DATABASE_URL=postgresql://root@127.0.0.1:26257/transactions?sslmode=disable
COCKROACH_ALLOW_INSECURE_LOCAL=true
```

Opsi tersebut hanya menerima `localhost`, `127.0.0.1`, atau `::1`; bukan IP publik. Jika cluster hanya dapat diakses di jaringan container internal, tunnel harus menunjuk endpoint yang memang dapat dijangkau dari server SSH. Koneksi SQL dan port HTTP DB Console adalah endpoint berbeda.

### Cluster Podman tim melalui SSH

Akses SSH langsung ke `banjut.warokponorogo.id:12122` mengembalikan `Connection refused` pada pengecekan pengguna. Jalur yang sebelumnya berhasil memakai Docker wstunnel ke `wss://ssh.banjut.warokponorogo.id`, meneruskan port lokal `2222` ke SSH server `192.168.1.2:22`.

**Terminal A:** jalankan Docker Desktop, lalu hidupkan wstunnel. Masukkan path prefix tim saat diminta; nilainya tidak disimpan di repository:

```powershell
$teamPathPrefix = Read-Host 'Path prefix wstunnel tim'
docker run --rm -it -p 127.0.0.1:2222:2222 ghcr.io/erebe/wstunnel:latest /home/app/wstunnel client -P $teamPathPrefix -L tcp://0.0.0.0:2222:192.168.1.2:22 wss://ssh.banjut.warokponorogo.id
```

Biarkan Terminal A tetap berjalan. Untuk memeriksa login secara manual, gunakan `ssh -p 2222 banjut@localhost` di terminal lain, lalu `exit` sesudah verifikasi.

**Terminal B:** jalankan script tunnel SQL. Default script memakai SSH `localhost:2222`. Target sebelumnya: container `cockroach1`, network `cockroachdb_default`, SQL `26257`, mode `--insecure`, database `indocommerce`. Karena SSH host timeout saat menghubungi IP internal container secara langsung, script membuat relay sementara di network Podman. Podman memilih port server yang kosong (`127.0.0.1::26257`), lalu script membaca hasilnya melalui `podman port`. SSH meneruskan `127.0.0.1:26257` laptop ke port yang benar-benar dialokasikan tersebut.

```powershell
.\scripts\connect_cockroach.ps1
```

Jalankan tanpa `-RemotePort` agar alokasi port otomatis aktif. Masukkan password SSH **dua kali**: pertama untuk membuat relay dan mengetahui port-nya, kedua untuk membuka forwarding dan menjaga relay selama sesi. Tunggu **RELAY READY** setelah login kedua. Run pertama dapat mengunduh `docker.io/alpine/socat:1.8.1.3` di server. Relay memeriksa akses TCP ke CockroachDB dari dalam jaringan container sebelum tahap forwarding; koneksi Django tetap harus diuji. Biarkan Terminal B terbuka. Jika memakai script lama yang masih berjalan, tutup tunnel lama dengan Ctrl+C dahulu agar port lokal tersedia.

Relay memiliki nama unik per sesi dan tidak memasang volume database. Script remote mencoba menghentikan relay miliknya saat sesi forwarding berakhir; `--rm` menghapus container yang berhenti. Bila proses dibatalkan di antara kedua login, atau koneksi terputus secara tidak normal dan relay tertinggal, gunakan perintah `podman stop indocommerce-sql-relay-...` dengan nama sesi yang dicetak. `-RemotePort 0` adalah default otomatis; nilai nonzero hanya untuk meminta port tertentu yang sudah diketahui kosong. Parameter lain: `-ContainerName`, `-ContainerNetwork`, `-SqlPort`, `-LocalPort`, `-SshHost`, dan `-SshPort`.

Script memakai IPv4 (`ssh -4`) secara default sebagai langkah penanganan kemungkinan masalah fallback IPv6 pada OpenSSH Windows. Parameter `-AddressFamily Auto` atau `-AddressFamily IPv6` tersedia bila diperlukan. Untuk diagnosis koneksi gunakan `-SshVerbose`. Jika muncul `banner exchange ... Connection refused`, coba koneksi SSH terpisah sebelum memeriksa database:

```powershell
ssh -4 -vv -p 2222 banjut@localhost
```

Jika port lokal `2222` menolak koneksi, periksa apakah container wstunnel masih berjalan. Jika koneksi lokal terbuka tetapi SSH gagal, periksa log wstunnel dan aksesnya ke `192.168.1.2:22`. Perubahan `.env` database tidak menyelesaikan kegagalan transport SSH ini.

**Terminal C:** isi dua baris `.env` sesuai output script, lalu instal driver dan cek koneksi:

```powershell
python -m pip install -r requirements-db.txt
python manage.py check_cockroach --tables
```

Script memerlukan DNS/jaringan ke server, autentikasi SSH, serta forwarding SSH yang diizinkan server. Keberadaan script belum membuktikan tunnel atau koneksi database berhasil. Kredensial SSH berbeda dari kredensial SQL; URL root tanpa password di atas hanya sesuai cluster pengembangan yang masih menggunakan `--insecure`.

Tes koneksi tanpa mengubah data atau menjalankan migrasi:

```powershell
python manage.py check_cockroach --tables
```

Hasil sukses menampilkan versi CockroachDB, database, user, dan daftar tabel. Kesalahan koneksi menghasilkan exit code nonzero tanpa mencetak connection string/password. Timeout koneksi default 10 detik. Jika URL belum diisi, Django tetap memakai SQLite dan perintah ini menjelaskan bahwa CockroachDB belum dikonfigurasi. Jika URL sudah diisi tetapi gagal tersambung, tidak ada fallback diam-diam ke SQLite.

Jika gagal, jalankan `python manage.py check_cockroach --tables --diagnose` untuk melihat target, kelas error driver, SQLSTATE bila tersedia, dan detail error yang sudah menyembunyikan URL koneksi/password. Login SSH yang berhasil belum menjamin forwarding SQL dapat mencapai container. Periksa juga terminal tunnel untuk pesan `channel ... open failed`. Password SSH tidak sama perannya dengan kredensial user SQL.

`python manage.py migrate` hanya diperlukan bila tabel internal Django (auth/session) ingin dibuat di database yang dipilih. Pengecekan koneksi tidak memerlukannya. Jangan jalankan migrasi ke database bersama sebelum menyepakati targetnya dengan tim.

**Batas tahap ini:** model dan halaman pembacaan finansial sudah terhubung ke konfigurasi CockroachDB. Dashboard menggunakan window terbatas, bukan statistik seluruh dataset. Loader lama tetap untuk skema e-commerce. Tabel simulasi saldo, eksperimen commit/rollback, concurrency, dan failure node belum diimplementasikan.

## Loader CockroachDB

Loader terpisah ini **tidak dipanggil oleh ETL**. Dry-run memeriksa header, tipe, keunikan, dan foreign key CSV tanpa membuka koneksi:

```powershell
python -m pipeline.load_cockroachdb --dry-run
```

Setelah koneksi terverifikasi dan tabel target `categories`, `orders`, `order_items` tersedia dengan skema yang sesuai CSV, jalankan `--execute` secara eksplisit. CLI membaca `.env` yang sama dengan Django:

```powershell
python -m pip install -r requirements-db.txt
python manage.py check_cockroach --tables
python -m pipeline.load_cockroachdb --execute
```

Loader memakai parameter SQL, batch, satu transaksi, upsert dalam urutan dependensi, dan retry terbatas untuk error transaksi `40001`. Loader tidak membuat tabel. Database `employees`/`transactions` dari dataset tim belum tentu memiliki skema e-commerce ini; periksa dahulu sebelum melakukan load. Integrasi database asli harus diverifikasi dengan `check_cockroach` saat endpoint dan kredensial tersedia.

## Pengujian

```powershell
python manage.py check
python manage.py test
```

Test memakai workbook sintetis kecil untuk parser, 17 kolom, banyak file, konflik order, foreign key, UUID stabil, pengulangan run, input kosong, multi-sheet, hasil lama saat gagal, dan loader dengan koneksi tiruan. Statistik workbook sintetis bukan statistik dataset asli.

`manage.py test` menggunakan `config.test_settings` secara default dengan SQLite sementara, sehingga tidak membuka atau menulis database tim. Tes finansial membuat tabel fixture sementara untuk memeriksa join, nominal bertanda dengan Decimal, cursor tanpa duplikasi, validasi parameter, render empat halaman live, metode HTTP tanpa jalur write, window kosong, serta halaman error tanpa kredensial atau fallback demo.

## Struktur

```text
config/                 Django, .env, konfigurasi SQLite/CockroachDB
dashboard/management/commands/check_cockroach.py  Tes koneksi read-only
dashboard/ analytics/ transactions/   Views dan Demo Data
templates/ static/      Tampilan dashboard
pipeline/extract.py     Baca workbook dan asal baris
pipeline/transform.py   Parser konservatif
pipeline/modules/        Categories, orders, order items
pipeline/validation.py  Pemeriksaan dan laporan
pipeline/run_etl.py     Controller ETL dan publikasi CSV
pipeline/load_cockroachdb.py  Loader database opsional
pipeline/tests/         Fixture dan automated tests
data/raw/               RAW_PUBLIC lokal
data/processed/         CSV hasil ETL
reports/ logs/           Laporan dan log lokal
```
