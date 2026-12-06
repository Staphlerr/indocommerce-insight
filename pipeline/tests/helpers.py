from pathlib import Path

import pandas as pd


def example_row(**changes):
    row = {
        "order_id": "A",
        "product_category": "Kitchen",
        "Status Pesanan": "Selesai",
        "Alasan Pembatalan": None,
        "Opsi Pengiriman": "Reguler",
        "Waktu Pesanan Dibuat": "2025-01-02 12:30",
        "Metode Pembayaran": "Saldo ShopeePay",
        "Jumlah": 1,
        "Returned quantity": 0,
        "Total Diskon": 0,
        "Total Berat": "500 gr",
        "Ongkos Kirim Dibayar oleh Pembeli": 0,
        "Estimasi Potongan Biaya Pengiriman": 10,
        "Total Pembayaran": "45.200",
        "Perkiraan Ongkos Kirim": 10,
        "Kota/Kabupaten": " Kota Bogor ",
        "Provinsi": " Jawa Barat ",
    }
    row.update(changes)
    return row


def write_workbook(path: Path, rows: list[dict], sheet: str = "Sheet1") -> None:
    pd.DataFrame(rows).to_excel(path, sheet_name=sheet, index=False)
