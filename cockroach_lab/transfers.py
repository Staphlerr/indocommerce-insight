"""Atomic simulated transfers. Only SQLSTATE 40001 gets automatic replay."""

from decimal import Decimal
import random
import re
import time
import uuid

from django.db import DatabaseError, transaction, connection
from django.db.models import F
from django.utils import timezone

from .models import Account, Transfer, Attempt


class Rejected(Exception):
    pass


class InjectedRollback(Exception):
    pass


def sqlstate(error):
    for candidate in (error, getattr(error, "__cause__", None)):
        state = getattr(candidate, "sqlstate", None)
        if isinstance(state, str) and re.fullmatch(r"[A-Z0-9]{5}", state):
            return state
    return ""


def _matches(transfer, source, destination, amount):
    return transfer.source_id == source and transfer.destination_id == destination and transfer.amount == amount


def transfer_money(request_id, source, destination, amount, *, fail_after_debit=False, hold_ms=0, max_retries=4, run_id=None):
    request_id, source, destination = (uuid.UUID(str(value)) for value in (request_id, source, destination))
    amount = Decimal(str(amount))
    if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000") or amount != amount.quantize(Decimal("0.01")):
        raise ValueError("Amount must be positive, at most 1,000,000, with two decimal places.")
    if source == destination or not 0 <= hold_ms <= 250:
        raise ValueError("Invalid accounts or hold duration.")
    if not 0 <= max_retries <= 8:
        raise ValueError("Invalid retry limit.")
    started = time.perf_counter()
    result = {"request_id": str(request_id), "source_id": str(source), "destination_id": str(destination),
              "amount": str(amount), "status": "FAILED", "retries": 0, "sqlstate": "", "duplicate": False, "message": ""}
    for retry in range(max_retries + 1):
        result["retries"] = retry
        try:
            # Each retry starts a fresh transaction, including reads and the idempotency check.
            with transaction.atomic(durable=True):
                if connection.settings_dict["ENGINE"] == "django_cockroachdb":
                    with connection.cursor() as cursor:
                        cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                        cursor.execute("SET LOCAL statement_timeout = '10s'")
                existing = Transfer.objects.filter(pk=request_id).first()
                if existing:
                    if not _matches(existing, source, destination, amount):
                        raise Rejected("Request ID already belongs to a different transfer.")
                    result["duplicate"] = True
                else:
                    accounts = list(Account.objects.select_for_update().filter(pk__in=[source, destination]).order_by("id"))
                    if len(accounts) != 2:
                        raise Rejected("Account not found.")
                    sender = next(account for account in accounts if account.pk == source)
                    if sender.balance < amount:
                        raise Rejected("Insufficient simulated balance.")
                    Transfer.objects.create(request_id=request_id, source_id=source, destination_id=destination, amount=amount)
                    changed = Account.objects.filter(pk=source, balance__gte=amount).update(balance=F("balance") - amount)
                    if changed != 1:
                        raise Rejected("Insufficient simulated balance.")
                    if hold_ms:
                        time.sleep(hold_ms / 1000)
                    if fail_after_debit:
                        raise InjectedRollback()
                    Account.objects.filter(pk=destination).update(balance=F("balance") + amount)
            result.update(status="COMMITTED", message="Already committed; no second debit." if result["duplicate"] else "Debit and credit committed together.")
            break
        except Rejected as exc:
            result.update(status="REJECTED", message=str(exc))
            break
        except InjectedRollback:
            result.update(status="ROLLED_BACK", message="Injected failure after debit; the entire transaction rolled back.")
            break
        except DatabaseError as exc:
            state = sqlstate(exc)
            result["sqlstate"] = state
            if state == "40001" and retry < max_retries:
                time.sleep(min(0.8, 0.025 * 2**retry) + random.uniform(0, 0.025))
                continue
            if state == "40001":
                result.update(status="FAILED", message="Serialization retry limit reached.")
                break
            # A lost response or ambiguous commit is not proof of rollback.
            connection.close()
            try:
                existing = Transfer.objects.filter(pk=request_id).first()
            except DatabaseError:
                existing = None
            if existing and _matches(existing, source, destination, amount):
                result.update(status="COMMITTED", duplicate=True, message="Commit confirmed by its request ID after a connection error.")
            elif state == "23505" and existing:
                result.update(status="REJECTED", message="Request ID belongs to a different transfer.")
            elif state.startswith("23"):
                result.update(status="REJECTED", message="A database constraint rejected this transfer.")
            else:
                result.update(status="UNKNOWN", message="Commit outcome could not be confirmed. Reconcile this same request ID; do not issue a new ID.")
            break
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
    result["created_at"] = timezone.now()
    attempt_id = uuid.uuid4()
    try:
        Attempt.objects.create(id=attempt_id, run_id=run_id, **{key: value for key, value in result.items()})
        result["logged"] = True
    except DatabaseError:
        result["logged"] = False
    result["attempt_id"] = str(attempt_id)
    return result
