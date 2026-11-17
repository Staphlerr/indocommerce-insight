"""Conservative, documented transformations for RAW_PUBLIC values."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import math
import re
import unicodedata
from typing import Any

from .extract import is_missing


class AmbiguousValue(ValueError):
    """A source value cannot be mapped safely to the target unit or type."""


NULL_WORDS = {"", "-", "n/a", "na", "nan", "none", "null"}
MONEY_FIELDS_WITH_UNCONFIRMED_UNIT = {"total_discount", "shipping_paid", "shipping_discount", "shipping_estimated"}
THOUSANDS = re.compile(r"^[+-]?\d{1,3}(?:\.\d{3})+$")
INTEGER = re.compile(r"^[+-]?\d+$")
WEIGHT = re.compile(r"^([+-]?\d+(?:[.,]\d+)?)\s*(gr|gram|grams|g|kg)$", re.IGNORECASE)
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$")


def clean_text(value: Any) -> str | None:
    if is_missing(value):
        return None
    text = " ".join(unicodedata.normalize("NFC", str(value)).strip().split())
    return None if text.casefold() in NULL_WORDS else text


def category_name(value: Any) -> str | None:
    # Whitespace is canonicalized; spelling and case remain distinct on purpose.
    return clean_text(value)


STATUS_MAP = {
    "selesai": "Completed",
    "batal": "Canceled",
    "sedang dikirim": "Shipped",
    "telah dikirim": "Shipped",
}
PAYMENT_MAP = {
    "cod (bayar di tempat)": "COD",
    "saldo shopeepay": "ShopeePay",
    "online payment": "Online Payment",
    "spaylater": "SPayLater",
    "seabank bayar instan": "SeaBank",
    "kartu kredit/debit": "Card",
}


def standardize_text(field_name: str, value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    if field_name == "order_status":
        if text.casefold().startswith("pesanan diterima, namun pembeli masih dapat mengajukan pengembalian hingga "):
            return "Delivered"
        return STATUS_MAP.get(text.casefold(), text)
    if field_name == "payment_method":
        return PAYMENT_MAP.get(text.casefold(), text)
    if field_name in {"province", "city"}:
        return text.upper()
    return text


def parse_timestamp(value: Any) -> datetime | None:
    if is_missing(value):
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = clean_text(value)
    if text is None:
        return None
    if not ISO_DATE.fullmatch(text):
        raise AmbiguousValue("Date is not an unambiguous ISO timestamp")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise AmbiguousValue("Invalid ISO timestamp") from exc


def parse_integer(value: Any) -> int | None:
    if is_missing(value):
        return None
    if isinstance(value, bool):
        raise AmbiguousValue("Boolean is not an integer quantity")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return int(value)
        raise AmbiguousValue("Fractional quantity")
    text = clean_text(value)
    if text is None:
        return None
    if not INTEGER.fullmatch(text):
        raise AmbiguousValue("Quantity must be a plain integer")
    return int(text)


def parse_weight_grams(value: Any) -> Decimal | None:
    if is_missing(value):
        return None
    text = clean_text(value)
    if text is None:
        return None
    match = WEIGHT.fullmatch(text)
    if not match:
        raise AmbiguousValue("Weight needs an explicit gr/g/kg unit")
    amount_text, unit = match.groups()
    if "," in amount_text and "." in amount_text:
        raise AmbiguousValue("Mixed weight separators")
    if re.fullmatch(r"[+-]?\d+[.,]\d{3}", amount_text):
        raise AmbiguousValue("Weight separator could mean thousands or decimals")
    amount = Decimal(amount_text.replace(",", "."))
    grams = amount * (1000 if unit.lower() == "kg" else 1)
    if grams < 0 or grams >= Decimal("1000000000000"):
        raise AmbiguousValue("Weight outside DECIMAL(14,2) range")
    if grams != grams.quantize(Decimal("0.01")):
        raise AmbiguousValue("Weight has more than two decimal places")
    return grams.quantize(Decimal("0.01"))


def parse_money(value: Any, field_name: str) -> Decimal | None:
    """Only explicit IDR integer/grouped text is scaled; numeric small-unit fields stay NULL.

    RAW_PUBLIC's shipping and discount numeric cells may be in rupiah or thousands
    of rupiah. Their nonzero values are withheld until their unit is verified.
    """
    if is_missing(value):
        return None
    if isinstance(value, bool):
        raise AmbiguousValue("Boolean is not a money amount")
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        if not number.is_finite():
            raise AmbiguousValue("Non-finite money amount")
        if number == 0:
            return Decimal("0.00")
        if field_name in MONEY_FIELDS_WITH_UNCONFIRMED_UNIT:
            raise AmbiguousValue("Numeric source unit is unconfirmed (rupiah vs thousands); value withheld")
        if number != number.to_integral_value():
            raise AmbiguousValue("Fractional Excel money value has unconfirmed scale")
    else:
        raw = clean_text(value)
        if raw is None:
            return None
        raw = re.sub(r"^(?:Rp\.?|IDR)\s*", "", raw, flags=re.IGNORECASE).replace(" ", "")
        if THOUSANDS.fullmatch(raw):
            number = Decimal(raw.replace(".", ""))
        elif INTEGER.fullmatch(raw):
            number = Decimal(raw)
            if number != 0 and field_name in MONEY_FIELDS_WITH_UNCONFIRMED_UNIT:
                raise AmbiguousValue("Plain-text source unit is unconfirmed; value withheld")
        else:
            raise AmbiguousValue("Money format is ambiguous; expected integer IDR or dot-grouped thousands")
    if abs(number) >= Decimal("10000000000000000"):
        raise AmbiguousValue("Money amount outside DECIMAL(18,2) range")
    return number.quantize(Decimal("0.01"))


def decimal_csv(value: Decimal | None) -> str:
    return "" if value is None else format(value, ".2f")


def timestamp_csv(value: datetime | None) -> str:
    return "" if value is None else value.strftime("%Y-%m-%d %H:%M:%S")
