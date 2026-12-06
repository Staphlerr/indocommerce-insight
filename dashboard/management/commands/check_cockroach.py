"""Read-only connection and table discovery through the Django backend."""

import re
from urllib.parse import quote, quote_plus

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections


def error_details(error, config):
    """Return useful driver diagnostics without echoing a DSN or password."""
    cause = error.__cause__ or error
    message = str(cause)
    message = re.sub(r"(?i)\bpostgres(?:ql)?://[^\s\"'<>]+", "[connection URL hidden]", message)
    message = re.sub(
        r"(?i)\b(password|passfile|sslkey)\s*=\s*(?:'[^']*'|\"[^\"]*\"|[^\s,;]+)",
        r"\1=[hidden]", message,
    )
    password = config.get("PASSWORD", "")
    if password:
        for value in {password, quote(password, safe=""), quote_plus(password, safe="")}:
            message = message.replace(value, "[hidden]")
    state = getattr(cause, "sqlstate", None) or getattr(error, "sqlstate", None)
    if not isinstance(state, str) or not re.fullmatch(r"[A-Z0-9]{5}", state):
        state = "unavailable"
    return type(cause).__name__, state, message


def failure_hint(error):
    cause = error.__cause__ or error
    state = getattr(cause, "sqlstate", None) or getattr(error, "sqlstate", None)
    message = str(cause).lower()
    if state == "3D000" or ("database" in message and "does not exist" in message):
        return "The selected SQL database does not exist. Check existing database names on the cluster."
    if state == "28P01" or "password authentication failed" in message:
        return "SQL authentication failed. The SQL user/password is separate from the SSH password."
    if state == "42501":
        return "The SQL user lacks permission for this check."
    if "timeout" in message or "timed out" in message:
        return "SQL connection timed out. Check the SQL tunnel terminal and whether the SSH host can reach the container SQL address."
    if "connection refused" in message:
        return "The SQL connection was refused. Check that the SQL tunnel is listening and its target is accepting connections."
    if "server closed" in message or "connection reset" in message:
        return "The SQL connection was closed. Inspect the SSH tunnel terminal for forwarding errors."
    if "ssl" in message or "certificate" in message:
        return "Check that the SQL TLS mode and certificates match the cluster."
    return "Check the SQL tunnel, database name, SQL credentials, and TLS configuration."


class Command(BaseCommand):
    help = "Verify CockroachDB connectivity without migrations or writes."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--tables", action="store_true", help="List user tables in the selected database")
        parser.add_argument("--diagnose", action="store_true", help="Show the target and sanitized driver error details")

    def handle(self, *args, **options):
        connection = connections["default"]
        if connection.settings_dict["ENGINE"] != "django_cockroachdb":
            raise CommandError("Set COCKROACH_DATABASE_URL in .env first; Django currently uses SQLite.")
        if options["diagnose"]:
            config = connection.settings_dict
            self.stdout.write(
                f"Target: {config.get('HOST')}:{config.get('PORT')}; database={config.get('NAME')}; "
                f"SQL user={config.get('USER')}; sslmode={config.get('OPTIONS', {}).get('sslmode')}"
            )
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT version(), current_database(), current_user")
                version, database, user = cursor.fetchone()
                if "cockroachdb" not in version.lower():
                    raise CommandError("The connected server is not CockroachDB.")
                tables = []
                if options["tables"]:
                    cursor.execute(
                        "SELECT table_schema, table_name FROM information_schema.tables "
                        "WHERE table_catalog = current_database() "
                        "AND table_schema NOT IN ('pg_catalog', 'information_schema', 'crdb_internal') "
                        "AND table_type = 'BASE TABLE' ORDER BY table_schema, table_name"
                    )
                    tables = cursor.fetchall()
        except DatabaseError as exc:
            detail = ""
            if options["diagnose"]:
                error_type, state, message = error_details(exc, connection.settings_dict)
                detail = f"\nDriver: {error_type}; SQLSTATE: {state}\nDetail: {message}"
            raise CommandError(
                f"CockroachDB connection/query failed. {failure_hint(exc)} No data was written.{detail}"
            ) from None
        finally:
            connection.close()
        self.stdout.write(self.style.SUCCESS("Connected to CockroachDB (read-only check)."))
        self.stdout.write(f"Server: {version}\nDatabase: {database}\nUser: {user}")
        if options["tables"]:
            self.stdout.write(f"Tables: {len(tables)}")
            for schema, table in tables:
                self.stdout.write(f"  {schema}.{table}")
