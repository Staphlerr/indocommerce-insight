from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import SimpleTestCase

from config.database import cockroach_database_config
from config.environment import load_local_env


class DatabaseConfigurationTests(SimpleTestCase):
    def test_cloud_uri_preserves_credentials_certificates_and_routing(self):
        config = cockroach_database_config(
            "postgresql://user%40team:p%40ss%2Fword@cluster.example:26257/transactions"
            "?sslmode=verify-full&sslrootcert=C%3A%2Fcerts%2Fca.crt&options=--cluster%3Dteam"
        )
        self.assertEqual(config["ENGINE"], "django_cockroachdb")
        self.assertEqual(config["NAME"], "transactions")
        self.assertEqual(config["USER"], "user@team")
        self.assertEqual(config["PASSWORD"], "p@ss/word")
        self.assertEqual(config["OPTIONS"]["sslrootcert"], "C:/certs/ca.crt")
        self.assertEqual(config["OPTIONS"]["options"], "--cluster=team")
        self.assertEqual(config["OPTIONS"]["connect_timeout"], 10)

    def test_insecure_connection_requires_both_loopback_and_explicit_opt_in(self):
        local = "postgresql://root@127.0.0.1:26257/transactions?sslmode=disable"
        with self.assertRaises(ValueError):
            cockroach_database_config(local)
        self.assertEqual(cockroach_database_config(local, allow_insecure_local=True)["OPTIONS"]["sslmode"], "disable")
        with self.assertRaises(ValueError):
            cockroach_database_config(local.replace("127.0.0.1", "remote.example"), allow_insecure_local=True)

    def test_invalid_urls_are_rejected_without_echoing_secrets(self):
        for suffix in (
            "/db", "/db?sslmode=require", "/db?sslmode=verify-full&sslmode=disable",
            "/db?sslmode=verify-full&host=other.example", "/db?sslmode=verify-full&connect_timeout=0",
            "/db?sslmode=verify-full&connect_timeout=no", "/?sslmode=verify-full",
            "/db?sslmode=verify-full#fragment",
        ):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError) as caught:
                cockroach_database_config("postgresql://user:secret-password@cluster.example" + suffix)
            self.assertNotIn("secret-password", str(caught.exception))

    def test_dotenv_does_not_override_process_environment(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DB_TEST_EXISTING": "process"}):
            path = Path(folder) / ".env"
            path.write_text('\ufeff# comment\nDB_TEST_EXISTING=file\nDB_TEST_NEW="local"\n', encoding="utf-8")
            load_local_env(path)
            self.assertEqual(os.environ["DB_TEST_EXISTING"], "process")
            self.assertEqual(os.environ["DB_TEST_NEW"], "local")


class CheckCockroachTests(SimpleTestCase):
    def test_read_only_connection_and_table_discovery(self):
        connection = MagicMock()
        connection.settings_dict = {"ENGINE": "django_cockroachdb"}
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = ("CockroachDB CCL v25.2.0", "transactions", "team")
        cursor.fetchall.return_value = [("public", "orders")]
        output = StringIO()
        with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
            call_command("check_cockroach", tables=True, stdout=output)
        self.assertIn("Connected to CockroachDB", output.getvalue())
        self.assertIn("public.orders", output.getvalue())
        self.assertTrue(all(call.args[0].startswith("SELECT ") for call in cursor.execute.call_args_list))
        connection.close.assert_called_once()

    def test_missing_configuration_does_not_connect_to_sqlite(self):
        connection = MagicMock()
        connection.settings_dict = {"ENGINE": "django.db.backends.sqlite3"}
        with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
            with self.assertRaisesRegex(CommandError, "currently uses SQLite"):
                call_command("check_cockroach")
        connection.cursor.assert_not_called()

    def test_connection_failure_hides_driver_credentials(self):
        connection = MagicMock()
        connection.settings_dict = {"ENGINE": "django_cockroachdb"}
        connection.cursor.side_effect = OperationalError("postgresql://user:secret-password@host/db")
        with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
            with self.assertRaises(CommandError) as caught:
                call_command("check_cockroach")
        self.assertNotIn("secret-password", str(caught.exception))
        connection.close.assert_called_once()

    def test_other_database_server_is_rejected(self):
        connection = MagicMock()
        connection.settings_dict = {"ENGINE": "django_cockroachdb"}
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = ("PostgreSQL 17", "db", "user")
        with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
            with self.assertRaisesRegex(CommandError, "not CockroachDB"):
                call_command("check_cockroach")
        connection.close.assert_called_once()

    def test_diagnostics_redact_passwords_and_connection_urls(self):
        connection = MagicMock()
        connection.settings_dict = {
            "ENGINE": "django_cockroachdb", "PASSWORD": "private@password",
            "HOST": "127.0.0.1", "PORT": 26257, "NAME": "indocommerce", "USER": "root",
            "OPTIONS": {"sslmode": "disable"},
        }
        connection.cursor.side_effect = OperationalError(
            "failed postgresql://user:private%40password@host/db "
            "password='another-secret' private@password private%40password"
        )
        output = StringIO()
        with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
            with self.assertRaises(CommandError) as caught:
                call_command("check_cockroach", diagnose=True, stdout=output)
        rendered = str(caught.exception) + output.getvalue()
        for secret in ("private@password", "private%40password", "another-secret", "postgresql://"):
            self.assertNotIn(secret, rendered)
        self.assertIn("127.0.0.1:26257", output.getvalue())
        self.assertIn("Driver: OperationalError", rendered)

    def test_timeout_and_missing_database_produce_different_guidance(self):
        class MissingDatabaseError(Exception):
            sqlstate = "3D000"

        for cause, expected in (
            (TimeoutError("connection timeout expired"), "SQL connection timed out"),
            (MissingDatabaseError("database does not exist"), "SQL database does not exist"),
        ):
            with self.subTest(expected=expected):
                connection = MagicMock()
                connection.settings_dict = {"ENGINE": "django_cockroachdb"}
                wrapped = OperationalError("Database error")
                wrapped.__cause__ = cause
                connection.cursor.side_effect = wrapped
                with patch("dashboard.management.commands.check_cockroach.connections", {"default": connection}):
                    with self.assertRaisesRegex(CommandError, expected):
                        call_command("check_cockroach")
