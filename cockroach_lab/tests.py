from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
import uuid
from unittest.mock import patch, MagicMock

from django.db import OperationalError, IntegrityError, transaction
from django.test import TransactionTestCase, TestCase, SimpleTestCase, Client as WebClient
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from .models import Account, Transfer, Attempt, Run
from .transfers import transfer_money
from .workloads import measurements, execute_run
from .inspection import historical_accounts, CockroachRequired, cluster_snapshot, query_plan, create_query_index


class TransferTests(TransactionTestCase):
    def setUp(self):
        self.a = Account.objects.create(label="Account A", balance=100, initial_balance=100)
        self.b = Account.objects.create(label="Account B", balance=100, initial_balance=100)

    def send(self, request_id=None, **kwargs):
        return transfer_money(request_id or uuid.uuid4(), self.a.pk, self.b.pk, Decimal("10.00"), **kwargs)

    def assert_balances(self, a, b):
        self.a.refresh_from_db(); self.b.refresh_from_db()
        self.assertEqual(self.a.balance, Decimal(a))
        self.assertEqual(self.b.balance, Decimal(b))
        self.assertEqual(self.a.balance + self.b.balance, Decimal("200"))

    def test_transfer_commits_debit_credit_and_ledger_atomically(self):
        result = self.send()
        self.assertEqual(result["status"], "COMMITTED")
        self.assertTrue(result["logged"])
        self.assert_balances("90", "110")
        self.assertEqual(Transfer.objects.count(), 1)
        self.assertEqual(Attempt.objects.get().status, "COMMITTED")

    def test_failure_after_debit_rolls_back_balance_and_ledger(self):
        result = self.send(fail_after_debit=True)
        self.assertEqual(result["status"], "ROLLED_BACK")
        self.assert_balances("100", "100")
        self.assertFalse(Transfer.objects.exists())
        self.assertEqual(Attempt.objects.get().status, "ROLLED_BACK")

    def test_insufficient_funds_do_not_change_any_balance(self):
        result = transfer_money(uuid.uuid4(), self.a.pk, self.b.pk, Decimal("101"))
        self.assertEqual(result["status"], "REJECTED")
        self.assert_balances("100", "100")
        self.assertFalse(Transfer.objects.exists())

    def test_same_request_id_does_not_debit_twice(self):
        request_id = uuid.uuid4()
        self.send(request_id)
        result = self.send(request_id)
        self.assertTrue(result["duplicate"])
        self.assertEqual(result["status"], "COMMITTED")
        self.assert_balances("90", "110")
        self.assertEqual(Transfer.objects.count(), 1)

    def test_reusing_request_id_with_different_payload_is_rejected(self):
        request_id = uuid.uuid4()
        self.send(request_id)
        result = transfer_money(request_id, self.a.pk, self.b.pk, Decimal("20"))
        self.assertEqual(result["status"], "REJECTED")
        self.assert_balances("90", "110")

    def test_serialization_error_retries_the_complete_transaction(self):
        class SerializationError(Exception):
            sqlstate = "40001"
        error = OperationalError("serialization failure")
        error.__cause__ = SerializationError()
        create = Transfer.objects.create
        calls = []
        def intermittent_create(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise error
            return create(*args, **kwargs)
        with patch("cockroach_lab.transfers.Transfer.objects.create", side_effect=intermittent_create), patch("cockroach_lab.transfers.time.sleep"):
            result = self.send()
        self.assertEqual(result["retries"], 1)
        self.assertEqual(result["status"], "COMMITTED")
        self.assert_balances("90", "110")
        self.assertEqual(Transfer.objects.count(), 1)

    def test_ambiguous_outcome_is_not_blindly_retried(self):
        class AmbiguousError(Exception):
            sqlstate = "40003"
        error = OperationalError("ambiguous outcome")
        error.__cause__ = AmbiguousError()
        with patch("cockroach_lab.transfers.Transfer.objects.create", side_effect=error) as create, patch("cockroach_lab.transfers.connection.close"):
            result = self.send()
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["retries"], 0)
        create.assert_called_once()
        self.assert_balances("100", "100")

    def test_commit_then_lost_response_is_reconciled_without_second_debit(self):
        class AmbiguousError(Exception):
            sqlstate = "40003"
        error = OperationalError("response lost after commit")
        error.__cause__ = AmbiguousError()
        real_atomic = transaction.atomic
        @contextmanager
        def commit_then_fail(*args, **kwargs):
            with real_atomic(*args, **kwargs):
                yield
            raise error
        with patch("cockroach_lab.transfers.transaction.atomic", side_effect=commit_then_fail), patch("cockroach_lab.transfers.connection.close"):
            result = self.send()
        self.assertEqual(result["status"], "COMMITTED")
        self.assertTrue(result["duplicate"])
        self.assert_balances("90", "110")
        self.assertEqual(Transfer.objects.count(), 1)

    def test_invalid_amount_is_rejected_before_writes(self):
        for amount in ("0", "-1", "0.001", "NaN", "Infinity", "1e100"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                transfer_money(uuid.uuid4(), self.a.pk, self.b.pk, amount)
        self.assert_balances("100", "100")
        self.assertFalse(Attempt.objects.exists())

    def test_database_constraint_blocks_negative_balance(self):
        with self.assertRaises(IntegrityError):
            Account.objects.filter(pk=self.a.pk).update(balance=-1)
        self.assert_balances("100", "100")

    def test_transfer_form_and_ledger_status(self):
        response = self.client.get(reverse("cockroach_lab:transfers"))
        self.assertContains(response, "Execute transfer")
        request_id = uuid.uuid4()
        response = self.client.post(reverse("cockroach_lab:transfers"), {
            "request_id": request_id, "source": self.a.pk, "destination": self.b.pk, "amount": "10.00",
        })
        self.assertContains(response, "COMMITTED")
        status = self.client.get(reverse("cockroach_lab:request_status", args=[request_id])).json()
        self.assertEqual(status["status"], "COMMITTED")
        self.assert_balances("90", "110")

    def test_writes_require_csrf_and_get_does_not_initialize_data(self):
        client = WebClient(enforce_csrf_checks=True)
        response = client.post(reverse("cockroach_lab:transfers"), {"amount": "10"})
        self.assertEqual(response.status_code, 403)
        self.client.get(reverse("cockroach_lab:transfers"))
        self.assertFalse(Transfer.objects.exists())

    def test_workload_runner_is_disabled_in_test_environment(self):
        with patch("cockroach_lab.views.launch_run") as launch:
            response = self.client.post(reverse("cockroach_lab:workloads"), {
                "kind": "concurrency", "workers": 2, "requests": 4, "duration": 10, "hold_ms": 0,
            })
        self.assertContains(response, "Background experiments are disabled")
        launch.assert_not_called()

    def test_run_status_marks_old_heartbeat_stale_and_escapes_observations(self):
        run = Run.objects.create(kind="failure", config={})
        Run.objects.filter(pk=run.pk).update(heartbeat_at=timezone.now() - timedelta(minutes=3))
        response = self.client.get(reverse("cockroach_lab:run_status", args=[run.pk]))
        self.assertEqual(response.json()["state"], "STALE")
        response = self.client.post(reverse("cockroach_lab:event", args=[run.pk]), {"kind": "note", "node": "cockroach3", "note": "<script>example</script>"})
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("cockroach_lab:run", args=[run.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<script>example</script>")

    def test_metadata_and_history_templates_render_real_service_results(self):
        with patch("cockroach_lab.views.cluster_snapshot", return_value={"version": "CockroachDB test", "database": "transactions", "user": "root", "table": "lab_accounts", "nodes": [{"node_id": 1, "address": "test:26257", "is_live": True}], "ranges": [{"range_id": 9, "lease_holder": 1, "replicas": [1,2,3], "voting_replicas": [1,2,3]}]}):
            self.assertContains(self.client.get(reverse("cockroach_lab:cluster")), "test:26257")
        with patch("cockroach_lab.views.historical_accounts", return_value={"as_of": timezone.now(), "rows": [{"label": "Account A", "past": Decimal("90"), "current": Decimal("100"), "delta": Decimal("10")}]}):
            self.assertContains(self.client.get(reverse("cockroach_lab:history")), "Account A")
        self.assertEqual(self.client.get(reverse("cockroach_lab:queries")).status_code, 200)

    def test_runner_records_measurements_and_restores_missing_attempt_logs(self):
        run = Run.objects.create(kind="concurrency", config={"workers": 2, "requests": 4, "duration": 10, "hold_ms": 0})
        def task(run_id, accounts, index, hold_ms):
            return {"request_id": str(uuid.uuid4()), "source_id": str(accounts[0]), "destination_id": str(accounts[1]), "amount": "1.00", "status": "COMMITTED" if index % 2 == 0 else "UNKNOWN", "retries": index % 2, "latency_ms": 10 + index, "sqlstate": "", "duplicate": False, "message": "Test outcome", "created_at": timezone.now(), "attempt_id": str(uuid.uuid4()), "logged": False}
        with patch("cockroach_lab.workloads._task", side_effect=task):
            execute_run(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.state, "COMPLETED")
        self.assertEqual(run.summary["committed"], 2)
        self.assertEqual(run.summary["unknown"], 2)
        self.assertEqual(run.attempts.count(), 4)
        self.assertTrue(run.summary["invariant_ok"])


class InspectionTests(SimpleTestCase):
    def test_percentiles_and_outcomes_include_failures_without_counting_them_as_commits(self):
        rows = [{"status": "COMMITTED" if i < 10 else "UNKNOWN", "latency_ms": i, "retries": 1} for i in range(1,21)]
        result = measurements(rows)
        self.assertEqual(result["p50_ms"], 10)
        self.assertEqual(result["p95_ms"], 19)
        self.assertEqual(result["committed"], 9)
        self.assertEqual(result["unknown"], 11)

    def test_cockroach_inspections_do_not_fabricate_results_on_sqlite(self):
        with self.assertRaises(CockroachRequired):
            cluster_snapshot()
        with self.assertRaises(CockroachRequired):
            historical_accounts(30)

    def test_untrusted_table_and_history_inputs_are_rejected_before_sql(self):
        with patch("cockroach_lab.inspection.require_cockroach"):
            with self.assertRaises(ValueError):
                cluster_snapshot("transactions; DROP TABLE users")
            with self.assertRaises(ValueError):
                historical_accounts(999999)

    def test_query_plan_binds_client_and_index_only_targets_lab_copy(self):
        fake = MagicMock()
        fake.settings_dict = {"ENGINE": "django_cockroachdb"}
        cursor = fake.cursor.return_value.__enter__.return_value
        cursor.description = [("index_name",)]
        cursor.fetchall.side_effect = [[("scan using lab query",)], [("lab_query_client_date",)]]
        with patch("cockroach_lab.inspection.connection", fake), patch("cockroach_lab.inspection.Run.objects.create"):
            result = query_plan(11)
            create_query_index()
        statement, parameters = cursor.execute.call_args_list[0].args
        self.assertIn("EXPLAIN ANALYZE", statement)
        self.assertIn("FROM lab_query_rows", statement)
        self.assertEqual(parameters, [11])
        self.assertTrue(result["index_present"])
        self.assertIn("ON lab_query_rows", cursor.execute.call_args_list[-1].args[0])

    def test_historical_read_uses_database_clock_and_preserves_decimal_difference(self):
        account_id = uuid.uuid4()
        now = timezone.now()
        fake = MagicMock()
        fake.settings_dict = {"ENGINE": "django_cockroachdb"}
        cursor = fake.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (now,)
        cursor.fetchall.return_value = [(account_id, "Account A", Decimal("90.10"))]
        current = [{"id": account_id, "label": "Account A", "balance": Decimal("100.12")}]
        with patch("cockroach_lab.inspection.connection", fake), patch("cockroach_lab.inspection.Account.objects.values", return_value=current):
            result = historical_accounts(30)
        self.assertEqual(result["as_of"], now - timedelta(seconds=30))
        self.assertEqual(result["rows"][0]["delta"], Decimal("10.02"))
        self.assertIn("AS OF SYSTEM TIME", cursor.execute.call_args_list[1].args[0])


class InitializationTests(TestCase):
    def test_initialization_is_repeatable_and_preserves_existing_balances(self):
        with patch("cockroach_lab.management.commands.init_cockroach_lab.call_command"):
            call_command("init_cockroach_lab", verbosity=0)
            self.assertEqual(Account.objects.count(), 4)
            account = Account.objects.first()
            Account.objects.filter(pk=account.pk).update(balance=Decimal("999.00"))
            call_command("init_cockroach_lab", verbosity=0)
        account.refresh_from_db()
        self.assertEqual(Account.objects.count(), 4)
        self.assertEqual(account.balance, Decimal("999.00"))
