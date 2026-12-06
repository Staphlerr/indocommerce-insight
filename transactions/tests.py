from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from django.db import OperationalError, connection
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.urls import reverse

from .models import Card, Client, Transaction
from .services import read_window, summarize


class SummaryTests(SimpleTestCase):
    def test_signed_amounts_and_missing_values_are_reported_without_payment_claims(self):
        common = {
            "date": datetime(2024, 1, 1, tzinfo=timezone.utc), "client_id": 1, "card_id": 2,
            "merchant_id": 3, "merchant_city": None, "merchant_state": None, "mcc": None,
            "use_chip": None, "card__card_brand": "Visa", "card__card_type": "Debit",
        }
        result = summarize([
            {**common, "id": 10, "amount": Decimal("0.10"), "errors": " "},
            {**common, "id": 9, "amount": Decimal("-0.03"), "errors": "Insufficient Balance"},
        ])
        self.assertEqual(result["net_amount"], Decimal("0.07"))
        self.assertEqual(result["average"], Decimal("0.035"))
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["distinct_clients"], 1)
        self.assertEqual(result["categories"], {"labels": ["Unknown"], "values": [2]})
        self.assertEqual(result["rows"][1]["amount"], "-0.03")
        self.assertNotIn("status", result["rows"][0])

    def test_empty_window_has_zero_metrics(self):
        result = summarize([])
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["net_amount"], Decimal("0"))
        self.assertEqual(result["daily"], {"labels": [], "values": []})


@override_settings(COCKROACH_DATABASE_URL="configured-financial-test")
class FinancialReadTests(TransactionTestCase):
    """Use only config.test_settings: unmanaged schema is created in test SQLite."""

    def setUp(self):
        super().setUp()
        # Tests own this temporary schema; the application never creates it.
        with connection.schema_editor() as editor:
            for model in (Client, Card, Transaction):
                editor.create_model(model)
        Client.objects.create(id=1, current_age=30, credit_score=700)
        Card.objects.create(id=2, client_id=1, card_brand="Visa", card_type="Debit", has_chip=True, credit_limit=Decimal("500"))
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        Transaction.objects.bulk_create([
            Transaction(
                id=index, date=start + timedelta(days=index % 3), client_id=1, card_id=2,
                amount=Decimal("1.25"), merchant_id=123, merchant_city="Example City",
                merchant_state="EX", mcc=1234, use_chip="Chip Transaction", errors=None,
            )
            for index in range(1, 103)
        ])

    def tearDown(self):
        with connection.schema_editor() as editor:
            for model in (Transaction, Card, Client):
                editor.delete_model(model)
        super().tearDown()

    def test_window_and_cursor_use_one_query_and_have_no_overlap(self):
        with self.assertNumQueries(1):
            first, more = read_window(100)
        self.assertTrue(more)
        self.assertEqual((first[0]["id"], first[-1]["id"]), (102, 3))
        second, more = read_window(100, before_id=3)
        self.assertEqual([row["id"] for row in second], [2, 1])
        self.assertFalse(more)
        self.assertFalse({row["id"] for row in first} & {row["id"] for row in second})

    def test_all_live_pages_render_actual_joined_data_and_scope(self):
        for name in ("dashboard:overview", "analytics:amounts", "analytics:cards", "transactions:list"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Live database")
                self.assertContains(response, "Visa")
                self.assertContains(response, "100 rows")
                self.assertContains(response, "before_id=3")
                self.assertNotContains(response, "Demo Data")
                self.assertNotContains(response, "Rp ")
                self.assertNotContains(response, "No live database connected")

    def test_invalid_cursor_and_window_are_rejected_without_queries(self):
        for params in ({"limit": "1000000"}, {"before_id": "abc"}, {"before_id": str(2**63)}):
            with self.subTest(params=params), self.assertNumQueries(0):
                self.assertEqual(self.client.get(reverse("transactions:list"), params).status_code, 400)

    def test_post_has_no_write_path(self):
        with self.assertNumQueries(0):
            self.assertEqual(self.client.post(reverse("transactions:list"), {"amount": "99"}).status_code, 405)

    def test_unavailable_database_does_not_fall_back_to_demo_or_leak_errors(self):
        with patch("transactions.finance_views.read_window", side_effect=OperationalError("credential-secret")):
            response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "Live data unavailable", status_code=503)
        self.assertNotContains(response, "credential-secret", status_code=503)
        self.assertNotContains(response, "Demo Data", status_code=503)
        self.assertNotContains(response, "Live database", status_code=503)

    def test_empty_cursor_window_is_valid(self):
        response = self.client.get(reverse("transactions:list"), {"before_id": 1})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No transactions in this ID window")
