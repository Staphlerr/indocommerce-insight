"""Profile RAW_PUBLIC Excel workbooks without transforming or loading them."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ALIASES = {
    "order ID": ("order_id", "id_pesanan", "nomor_pesanan", "order id"),
    "transaction date": ("waktu_pesanan_dibuat", "tanggal_pesanan", "tanggal_transaksi", "order_date", "created_at"),
    "order status": ("status_pesanan", "order_status", "status"),
    "payment method": ("metode_pembayaran", "payment_method", "payment_type"),
    "product category": ("product_categories", "kategori_produk", "product_category", "category"),
    "province": ("provinsi", "province"),
}
NUMERIC_HINTS = ("total", "qty", "quantity", "weight", "berat", "diskon", "discount", "ongkos", "biaya", "potongan", "pembayaran", "payment", "harga", "price", "amount")


def normalize(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def matching_columns(frame: pd.DataFrame, field: str) -> list[str]:
    aliases = set(ALIASES[field])
    return [str(col) for col in frame.columns if normalize(col) in aliases]


def cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def categorical_summary(frame: pd.DataFrame, field: str) -> list[str]:
    columns = matching_columns(frame, field)
    if not columns:
        return [f"- {field.title()}: column not found in available schema."]
    lines = []
    for column in columns:
        counts = frame[column].dropna().astype(str).str.strip().value_counts().head(10)
        lines.append(f"- **{field.title()}** (`{cell(column)}`): {frame[column].nunique(dropna=True)} distinct non-null values; top values: " + (", ".join(f"`{cell(k)}` ({v})" for k, v in counts.items()) if not counts.empty else "none"))
    return lines


def numeric_issues(frame: pd.DataFrame) -> list[str]:
    issues = []
    categorical_aliases = {alias for field in ("order status", "payment method", "product category", "province") for alias in ALIASES[field]}
    for column in frame.columns:
        normalized = normalize(column)
        if normalized in categorical_aliases or not any(hint in normalized for hint in NUMERIC_HINTS):
            continue
        values = frame[column].dropna()
        if values.empty:
            continue
        text_values = values[values.map(lambda value: isinstance(value, str))].astype(str).str.strip()
        if text_values.empty:
            continue
        examples = text_values.head(3).tolist()
        patterns = set()
        if text_values.str.contains(r"(?i)rp|idr", regex=True).any():
            patterns.add("currency symbols")
        if text_values.str.contains(r"\d[.,]\d{3}(?:[.,]|$)", regex=True).any():
            patterns.add("possible thousands separators")
        if text_values.str.contains(r"\d,\d{1,2}$", regex=True).any():
            patterns.add("decimal commas")
        if text_values.str.contains(r"[^\d\s.,+\-]", regex=True).any():
            patterns.add("other text")
        if len(text_values) < len(values):
            patterns.add("mixed numeric and text cells")
        if not patterns:
            patterns.add("numbers stored as text")
        issues.append(f"- `{cell(column)}`: {', '.join(sorted(patterns))}; examples: {', '.join(f'`{cell(v)}`' for v in examples)}")
    return issues


def build_report(input_dir: Path) -> str:
    files = sorted(path for path in input_dir.glob("*.xlsx") if not path.name.startswith("~$")) if input_dir.is_dir() else []
    lines = ["# RAW_PUBLIC dataset profile", "", "Generated from local Excel files only. Counts below reflect the files found for this run.", "", f"- Excel files found: **{len(files)}**"]
    if not files:
        return "\n".join(lines + ["- Records read: **0**", "", "No `.xlsx` files were found. Place RAW_PUBLIC workbooks in `data/raw/` and rerun this script.", ""])

    frames: list[pd.DataFrame] = []
    sheet_labels: list[tuple[str, str]] = []
    errors: list[str] = []
    lines += ["", "## Files and sheets", "", "| File | Sheet | Records | Columns |", "| --- | --- | ---: | ---: |"]
    for path in files:
        try:
            with pd.ExcelFile(path) as workbook:
                for sheet in workbook.sheet_names:
                    try:
                        frame = pd.read_excel(workbook, sheet_name=sheet)
                    except Exception as exc:
                        errors.append(f"`{cell(path.name)}` / `{cell(sheet)}`: {cell(exc)}")
                        continue
                    frame.columns = [str(column).strip() for column in frame.columns]
                    frames.append(frame)
                    sheet_labels.append((path.name, sheet))
                    lines.append(f"| {cell(path.name)} | {cell(sheet)} | {len(frame)} | {len(frame.columns)} |")
        except Exception as exc:
            errors.append(f"`{cell(path.name)}`: {cell(exc)}")

    total = sum(len(frame) for frame in frames)
    lines += ["", f"- Records read: **{total}**", f"- Sheets read: **{len(frames)}**"]
    if errors:
        lines += ["", "## Read warnings", ""] + [f"- {error}" for error in errors]
    if not frames:
        return "\n".join(lines + ["", "No readable worksheets were found.", ""])

    lines += ["", "## Schema by sheet", ""]
    for (file_name, sheet_name), frame in zip(sheet_labels, frames):
        lines += [f"### `{cell(file_name)}` / `{cell(sheet_name)}`", "", "| Column | Pandas dtype | Missing |", "| --- | --- | ---: |"]
        lines += [f"| {cell(column)} | {frame[column].dtype} | {int(frame[column].isna().sum())} |" for column in frame.columns]
        lines.append("")

    combined = pd.concat(frames, ignore_index=True, sort=False)
    lines += ["## Data quality", "", f"- Exact duplicate rows across all sheets: **{int(combined.duplicated().sum())}**. This counts repeated full rows, not repeated order IDs."]
    id_columns = matching_columns(combined, "order ID")
    if id_columns:
        order_ids = combined[id_columns[0]].dropna().astype(str).str.strip()
        repeated = order_ids[order_ids.duplicated(keep=False)]
        lines.append(f"- Repeated order IDs in `{cell(id_columns[0])}`: **{repeated.nunique()} distinct IDs**, **{len(repeated)} rows**. Multiple item-level records may belong to one order; this is informational, not an error.")
    else:
        lines.append("- Repeated order IDs: unavailable; no recognized order ID column.")
    lines += ["", "### Missing values (combined schema)", "", "| Column | Missing |", "| --- | ---: |"]
    lines += [f"| {cell(column)} | {int(combined[column].isna().sum())} |" for column in combined.columns]
    lines += ["", "### Transaction date ranges", ""]
    date_columns = matching_columns(combined, "transaction date")
    if date_columns:
        for column in date_columns:
            dates = pd.to_datetime(combined[column], errors="coerce")
            valid = dates.dropna()
            lines.append(f"- `{cell(column)}`: {valid.min()} to {valid.max()} ({len(valid)} parseable, {int(combined[column].notna().sum() - len(valid))} unparseable non-null)." if len(valid) else f"- `{cell(column)}`: no parseable dates.")
    else:
        lines.append("- No recognized transaction date column.")
    lines += ["", "### Categorical fields", ""]
    for field in ("order status", "payment method", "product category", "province"):
        lines.extend(categorical_summary(combined, field))
    lines += ["", "### Potential numeric format issues", ""]
    lines += numeric_issues(combined) or ["- No obvious text-formatted numeric values found in recognized numeric columns."]
    lines += ["", "Schema names are discovered from the files; unrecognized columns remain in the schema tables above. Review warnings before designing the ETL mapping.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "dataset_profile.md")
    args = parser.parse_args()
    report = build_report(args.input_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
