"""Read RAW_PUBLIC workbooks once and retain Excel row provenance."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

import pandas as pd


def header_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


# Only these columns enter the ETL. Other RAW_PUBLIC columns may contain private data.
RAW_COLUMNS = {
    "order_id": "order_id",
    "product_category": "product_category",
    "waktu_pesanan_dibuat": "order_date",
    "status_pesanan": "order_status",
    "alasan_pembatalan": "cancellation_reason",
    "metode_pembayaran": "payment_method",
    "opsi_pengiriman": "shipping_method",
    "provinsi": "province",
    "kota_kabupaten": "city",
    "total_pembayaran": "total_payment",
    "total_diskon": "total_discount",
    "ongkos_kirim_dibayar_oleh_pembeli": "shipping_paid",
    "estimasi_potongan_biaya_pengiriman": "shipping_discount",
    "perkiraan_ongkos_kirim": "shipping_estimated",
    "jumlah": "quantity",
    "returned_quantity": "returned_quantity",
    "total_berat": "weight_grams",
}
FIELDS = tuple(RAW_COLUMNS.values())
REQUIRED_FIELDS = {"order_id", "product_category", "quantity", "total_payment"}


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


@dataclass(frozen=True)
class SourceRow:
    source_file: str
    source_row: int  # Actual Excel row; header occupies row 1.
    sheet: str
    values: dict[str, Any]

    @property
    def key(self) -> tuple[str, int]:
        return self.source_file, self.source_row


@dataclass
class ExtractedData:
    rows: list[SourceRow] = field(default_factory=list)
    files_found: int = 0
    files_processed: int = 0
    sheets_processed: int = 0
    missing_values: Counter[str] = field(default_factory=Counter)
    duplicate_rows: int = 0
    repeated_order_ids: int = 0
    unique_order_ids: int = 0
    schema_warnings: list[str] = field(default_factory=list)
    file_summaries: list[dict[str, Any]] = field(default_factory=list)


class ExtractionError(ValueError):
    pass


def extract_workbooks(input_dir: Path) -> ExtractedData:
    files = sorted(path for path in input_dir.glob("*.xlsx") if not path.name.startswith("~$")) if input_dir.is_dir() else []
    result = ExtractedData(files_found=len(files))
    if not files:
        raise ExtractionError(f"No .xlsx files found in {input_dir}")

    fingerprints: Counter[tuple[Any, ...]] = Counter()
    order_ids: Counter[str] = Counter()
    for path in files:
        try:
            with pd.ExcelFile(path) as workbook:
                nonempty_sheets = 0
                for sheet in workbook.sheet_names:
                    frame = pd.read_excel(workbook, sheet_name=sheet, dtype=object)
                    if frame.empty:
                        continue
                    nonempty_sheets += 1
                    if nonempty_sheets > 1:
                        raise ExtractionError(
                            f"{path.name} has multiple nonempty worksheets. "
                            "The target key (source_file, source_row) cannot distinguish them."
                        )
                    mapped: dict[str, str] = {}
                    for column in frame.columns:
                        field_name = RAW_COLUMNS.get(header_key(column))
                        if field_name:
                            if field_name in mapped:
                                raise ExtractionError(f"{path.name}/{sheet}: duplicate mapped column {field_name}")
                            mapped[field_name] = column
                    absent = REQUIRED_FIELDS - mapped.keys()
                    if absent:
                        raise ExtractionError(f"{path.name}/{sheet}: missing required columns: {', '.join(sorted(absent))}")
                    optional = set(FIELDS) - mapped.keys()
                    if optional:
                        result.schema_warnings.append(f"{path.name}/{sheet}: absent optional columns {', '.join(sorted(optional))}; output fields will be NULL")
                    result.sheets_processed += 1
                    result.file_summaries.append({"file": path.name, "sheet": sheet, "rows": len(frame), "mapped_columns": len(mapped)})
                    for row_number, values in enumerate(frame.itertuples(index=False, name=None), start=2):
                        source_values = {field_name: values[frame.columns.get_loc(column)] for field_name, column in mapped.items()}
                        for field_name in FIELDS:
                            if field_name not in source_values or is_missing(source_values[field_name]) or str(source_values[field_name]).strip() == "":
                                result.missing_values[field_name] += 1
                        source = SourceRow(path.name, row_number, sheet, source_values)
                        result.rows.append(source)
                        fingerprint = tuple((header_key(column), "" if is_missing(value) else str(value)) for column, value in zip(frame.columns, values))
                        fingerprints[fingerprint] += 1
                        raw_id = source_values.get("order_id")
                        if not is_missing(raw_id) and str(raw_id).strip():
                            order_ids[str(raw_id).strip()] += 1
                if not nonempty_sheets:
                    result.schema_warnings.append(f"{path.name}: no nonempty worksheet")
            result.files_processed += 1
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError(f"Cannot read {path.name}: {exc}") from exc

    result.duplicate_rows = sum(count - 1 for count in fingerprints.values() if count > 1)
    result.repeated_order_ids = sum(count > 1 for count in order_ids.values())
    result.unique_order_ids = len(order_ids)
    if not result.rows:
        raise ExtractionError("No source rows found in the Excel files")
    return result
