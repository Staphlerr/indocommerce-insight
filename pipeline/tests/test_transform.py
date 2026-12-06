from datetime import datetime
from decimal import Decimal
from unittest import TestCase

from pipeline.transform import (
    AmbiguousValue, category_name, parse_integer, parse_money,
    parse_timestamp, parse_weight_grams, standardize_text,
)


class TransformTests(TestCase):
    def test_money_is_decimal_and_conservative(self):
        self.assertEqual(parse_money("45.200", "total_payment"), Decimal("45200.00"))
        self.assertEqual(parse_money("1.141.000", "total_payment"), Decimal("1141000.00"))
        self.assertEqual(parse_money(45200, "total_payment"), Decimal("45200.00"))
        self.assertEqual(parse_money(0, "shipping_estimated"), Decimal("0.00"))
        for value, field in (("7.5", "total_payment"), (7.5, "total_payment"), (10, "shipping_estimated")):
            with self.subTest(value=value, field=field), self.assertRaises(AmbiguousValue):
                parse_money(value, field)

    def test_dates_quantities_and_weight(self):
        self.assertEqual(parse_timestamp("2025-01-02 12:30"), datetime(2025, 1, 2, 12, 30))
        self.assertEqual(parse_integer("2"), 2)
        self.assertEqual(parse_weight_grams("1.5 kg"), Decimal("1500.00"))
        with self.assertRaises(AmbiguousValue):
            parse_weight_grams("1.000 gr")
        with self.assertRaises(AmbiguousValue):
            parse_integer("2.5")

    def test_text_rules_preserve_distinct_categories(self):
        self.assertEqual(category_name("  Home  &   Living "), "Home & Living")
        self.assertNotEqual(category_name("Kitchen"), category_name("kitchen"))
        self.assertEqual(standardize_text("order_status", "Selesai"), "Completed")
        self.assertEqual(standardize_text("province", " jawa barat "), "JAWA BARAT")
