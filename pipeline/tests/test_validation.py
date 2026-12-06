from decimal import Decimal
from unittest import TestCase

from pipeline.extract import ExtractedData, SourceRow
from pipeline.validation import validate_outputs


class ValidationTests(TestCase):
    def test_detects_broken_foreign_keys(self):
        source = ExtractedData(rows=[SourceRow("a.xlsx", 2, "Sheet1", {})], unique_order_ids=1)
        checks = validate_outputs(
            source,
            [{"category_id": "C1", "category_name": "Kitchen"}],
            [{"order_id": "A", "total_payment": Decimal("100.00")}],
            [{"item_id": "I1", "order_id": "missing", "category_id": "C1", "source_file": "a.xlsx", "source_row": 2}],
            set(),
            {"A": Decimal("100.00")},
        )
        self.assertFalse(checks["all order_items.order_id exist"])

    def test_repeated_order_payment_cannot_be_summed(self):
        source = ExtractedData(rows=[
            SourceRow("a.xlsx", 2, "Sheet1", {"order_id": "A", "total_payment": "100"}),
            SourceRow("a.xlsx", 3, "Sheet1", {"order_id": "A", "total_payment": "100"}),
        ], unique_order_ids=1)
        checks = validate_outputs(source, [], [{"order_id": "A", "total_payment": Decimal("200.00")}], [], {("a.xlsx", 2), ("a.xlsx", 3)}, {"A": Decimal("200.00")})
        self.assertFalse(checks["order payments not summed across item rows"])
