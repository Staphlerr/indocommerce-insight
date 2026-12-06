"""Fixed, bounded CockroachDB inspection queries; no arbitrary SQL input."""

from datetime import timedelta
from decimal import Decimal
import time

from django.db import connection, transaction

from transactions.models import Transaction
from .models import Account, QueryRow, Run


class CockroachRequired(ValueError):
    pass


def require_cockroach():
    if connection.settings_dict["ENGINE"] != "django_cockroachdb":
        raise CockroachRequired("This inspection requires a CockroachDB connection.")


def _dicts(cursor):
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def cluster_snapshot(table="transactions"):
    require_cockroach()
    if table not in {"transactions", "lab_accounts", "lab_transfers"}:
        raise ValueError("Unsupported table")
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            # v26.2 gates some diagnostic virtual tables. Scope access to this
            # inspection transaction; the setting resets on exit.
            cursor.execute("SET LOCAL allow_unsafe_internals = true")
            cursor.execute("SELECT version(), current_database(), current_user")
            version, database, user = cursor.fetchone()
            cursor.execute("SELECT * FROM crdb_internal.gossip_nodes LIMIT 100")
            raw_nodes = _dicts(cursor)
            nodes = [{key: row.get(key) for key in ("node_id", "address", "sql_address", "locality", "is_live")} for row in raw_nodes]
            cursor.execute(f"SELECT range_id, lease_holder, replicas, voting_replicas FROM [SHOW RANGES FROM TABLE {table} WITH DETAILS] LIMIT 100")
            ranges = _dicts(cursor)
    return {"version": version, "database": database, "user": user, "nodes": nodes, "ranges": ranges, "table": table}


def prepare_query_sample(limit=10000):
    if limit not in {1000, 10000, 50000}:
        raise ValueError("Unsupported sample size")
    rows = list(Transaction.objects.order_by("-id").values("id", "client_id", "date", "amount", "merchant_id")[:limit])
    QueryRow.objects.bulk_create([QueryRow(**row) for row in rows], batch_size=500, ignore_conflicts=True)
    return len(rows)


def create_query_index():
    # This index only touches the dedicated lab copy.
    require_cockroach()
    with connection.cursor() as cursor:
        cursor.execute("CREATE INDEX IF NOT EXISTS lab_query_client_date ON lab_query_rows (client_id, date DESC) STORING (amount, merchant_id)")


def query_plan(client_id):
    require_cockroach()
    client_id = int(client_id)
    started = time.perf_counter()
    with connection.cursor() as cursor:
        cursor.execute("EXPLAIN ANALYZE SELECT id, date, amount, merchant_id FROM lab_query_rows WHERE client_id = %s ORDER BY date DESC LIMIT 100", [client_id])
        plan = "\n".join(str(row[0]) for row in cursor.fetchall())[:50000]
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        cursor.execute("SHOW INDEXES FROM lab_query_rows")
        indexes = _dicts(cursor)
    result = {"client_id": client_id, "plan": plan, "roundtrip_ms": elapsed,
              "index_present": any(row.get("index_name") == "lab_query_client_date" for row in indexes)}
    Run.objects.create(kind="query", state="COMPLETED", config={"client_id": client_id}, summary=result)
    return result


def historical_accounts(seconds):
    require_cockroach()
    if seconds not in {10, 30, 60, 300}:
        raise ValueError("Choose 10, 30, 60, or 300 seconds.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_timestamp")
        server_now = cursor.fetchone()[0]
        as_of = server_now - timedelta(seconds=seconds)
        # The literal is generated from the database's datetime and a fixed offset;
        # no user-provided SQL is interpolated. AS OF does not accept placeholders.
        literal = as_of.isoformat()
        cursor.execute(f"SELECT id, label, balance FROM lab_accounts AS OF SYSTEM TIME '{literal}' ORDER BY label")
        past = {str(row[0]): {"label": row[1], "balance": row[2]} for row in cursor.fetchall()}
    current = list(Account.objects.values("id", "label", "balance"))
    rows = [{"label": row["label"], "current": row["balance"], "past": past.get(str(row["id"]), {}).get("balance"),
             "delta": row["balance"] - past[str(row["id"])]["balance"] if str(row["id"]) in past else None} for row in current]
    return {"as_of": as_of, "server_now": server_now, "rows": rows}
