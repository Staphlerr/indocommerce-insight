import uuid

from django.db import models
from django.db.models import Q, F
from django.utils import timezone


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=60, unique=True)
    balance = models.DecimalField(max_digits=18, decimal_places=2)
    initial_balance = models.DecimalField(max_digits=18, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lab_accounts"
        ordering = ["label"]
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0), name="lab_balance_nonnegative")]

    def __str__(self):
        return self.label


class Transfer(models.Model):
    request_id = models.UUIDField(primary_key=True, editable=False)
    source = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="outgoing")
    destination = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="incoming")
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lab_transfers"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="lab_transfer_positive"),
            models.CheckConstraint(condition=~Q(source=F("destination")), name="lab_transfer_distinct_accounts"),
        ]


class Run(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=20)
    state = models.CharField(max_length=20, default="RUNNING")
    config = models.JSONField(default=dict)
    summary = models.JSONField(default=dict)
    started_at = models.DateTimeField(auto_now_add=True)
    heartbeat_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "lab_runs"
        ordering = ["-started_at"]


class Attempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(Run, on_delete=models.PROTECT, null=True, related_name="attempts")
    request_id = models.UUIDField()
    source_id = models.UUIDField()
    destination_id = models.UUIDField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    status = models.CharField(max_length=20)
    retries = models.PositiveIntegerField(default=0)
    latency_ms = models.FloatField(default=0)
    sqlstate = models.CharField(max_length=8, blank=True)
    duplicate = models.BooleanField(default=False)
    message = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "lab_attempts"
        ordering = ["-created_at"]


class Event(models.Model):
    run = models.ForeignKey(Run, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=20)
    node = models.CharField(max_length=40, blank=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lab_events"


class QueryRow(models.Model):
    id = models.BigIntegerField(primary_key=True)
    client_id = models.BigIntegerField()
    date = models.DateTimeField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    merchant_id = models.BigIntegerField()

    class Meta:
        db_table = "lab_query_rows"
