"""Small in-process experiment runner; no node administration is performed here."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
import math
import threading
import time
import uuid

from django.db import close_old_connections, connections, DatabaseError
from django.db.models import Sum
from django.utils import timezone

from .models import Account, Run, Attempt
from .transfers import transfer_money

_launch_lock = threading.Lock()
_active = set()


def totals():
    values = Account.objects.aggregate(balance=Sum("balance"), initial=Sum("initial_balance"))
    return {key: str(value or Decimal("0")) for key, value in values.items()}


def measurements(results):
    counts = Counter(row["status"] for row in results)
    timings = sorted(row["latency_ms"] for row in results)
    return {
        "total": len(results), "committed": counts["COMMITTED"], "rejected": counts["REJECTED"],
        "rolled_back": counts["ROLLED_BACK"], "failed": counts["FAILED"], "unknown": counts["UNKNOWN"],
        "retries": sum(row["retries"] for row in results),
        "p50_ms": timings[math.ceil(len(timings) * .5) - 1] if timings else 0,
        "p95_ms": timings[math.ceil(len(timings) * .95) - 1] if timings else 0,
    }


def _task(run_id, accounts, index, hold_ms):
    close_old_connections()
    try:
        # Alternate the same account pair to create a contended workload.
        source, destination = accounts if index % 2 == 0 else accounts[::-1]
        return transfer_money(uuid.uuid4(), source, destination, Decimal("1.00"), hold_ms=hold_ms, run_id=run_id)
    finally:
        connections.close_all()


def execute_run(run_id):
    close_old_connections()
    results = []
    started = time.monotonic()
    try:
        run = Run.objects.get(pk=run_id)
        config = run.config
        accounts = list(Account.objects.values_list("id", flat=True)[:2])
        if len(accounts) != 2:
            raise ValueError("Initialize at least two lab accounts first.")
        before = totals()
        deadline = started + config["duration"]
        index = 0
        with ThreadPoolExecutor(max_workers=config["workers"]) as pool:
            # Batches bound outstanding work even during a connection outage.
            while True:
                if run.kind == "concurrency":
                    remaining = config["requests"] - index
                    if remaining <= 0:
                        break
                    batch_size = min(config["workers"], remaining)
                else:
                    if time.monotonic() >= deadline or index >= 2000:
                        break
                    batch_size = config["workers"]
                futures = [pool.submit(_task, run_id, accounts, index + offset, config["hold_ms"]) for offset in range(batch_size)]
                index += batch_size
                for future in as_completed(futures):
                    results.append(future.result())
                summary = {**measurements(results), "balance_before": before["balance"], "elapsed_s": round(time.monotonic() - started, 2)}
                try:
                    Run.objects.filter(pk=run_id).update(summary=summary, heartbeat_at=timezone.now())
                except DatabaseError:
                    connections.close_all()
                if run.kind == "failure":
                    time.sleep(.25)
        try:
            after = totals()
            invariant = Decimal(before["balance"]) == Decimal(after["balance"]) == Decimal(after["initial"])
        except DatabaseError:
            after, invariant = {"balance": None}, None
        elapsed = max(time.monotonic() - started, .001)
        summary = {**measurements(results), "balance_before": before["balance"], "balance_after": after["balance"],
                   "invariant_ok": invariant, "elapsed_s": round(elapsed, 2), "requests_per_second": round(len(results) / elapsed, 2)}
        # Restore logs that could not be saved while the gateway was unavailable.
        missing = []
        for result in results:
            if not result["logged"]:
                fields = {key: result[key] for key in ("request_id", "source_id", "destination_id", "amount", "status", "retries", "latency_ms", "sqlstate", "duplicate", "message", "created_at")}
                missing.append(Attempt(id=result["attempt_id"], run_id=run_id, **fields))
        if missing:
            Attempt.objects.bulk_create(missing, ignore_conflicts=True)
        Run.objects.filter(pk=run_id).update(state="COMPLETED", summary=summary, heartbeat_at=timezone.now(), finished_at=timezone.now())
    except Exception:
        # Persist only a generic runner error; driver exceptions can contain secrets.
        try:
            Run.objects.filter(pk=run_id).update(
                state="ERROR", summary={**measurements(results), "message": "Runner interrupted or database unavailable. Reconcile UNKNOWN request IDs before interpreting results."},
                heartbeat_at=timezone.now(), finished_at=timezone.now(),
            )
        except DatabaseError:
            pass
    finally:
        connections.close_all()
        with _launch_lock:
            _active.discard(str(run_id))


def launch_run(config):
    if connections["default"].settings_dict["ENGINE"] != "django_cockroachdb":
        raise ValueError("Concurrent experiments require a CockroachDB connection.")
    with _launch_lock:
        if _active:
            raise ValueError("An experiment is already running in this server process.")
        run = Run.objects.create(kind=config["kind"], config=config)
        _active.add(str(run.pk))
        thread = threading.Thread(target=execute_run, args=(run.pk,), daemon=True, name=f"cockroach-lab-{run.pk}")
        try:
            thread.start()
        except Exception:
            _active.discard(str(run.pk))
            Run.objects.filter(pk=run.pk).update(state="ERROR", finished_at=timezone.now())
            raise
        return run
