"""Partial mappings of existing financial tables; no schema changes are managed here.

Card numbers, CVVs, and street addresses are intentionally not mapped. All views
use explicit projections; these models do not make the underlying tables read-only.
"""

from django.db import models


class Client(models.Model):
    id = models.BigIntegerField(primary_key=True)
    current_age = models.SmallIntegerField()
    credit_score = models.SmallIntegerField(null=True)

    class Meta:
        managed = False
        db_table = "users"


class Card(models.Model):
    id = models.BigIntegerField(primary_key=True)
    client = models.ForeignKey(Client, on_delete=models.DO_NOTHING)
    card_brand = models.TextField()
    card_type = models.TextField()
    has_chip = models.BooleanField(null=True)
    credit_limit = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        managed = False
        db_table = "cards"


class Transaction(models.Model):
    id = models.BigIntegerField(primary_key=True)
    date = models.DateTimeField()
    client = models.ForeignKey(Client, on_delete=models.DO_NOTHING)
    card = models.ForeignKey(Card, on_delete=models.DO_NOTHING)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    use_chip = models.TextField(null=True)
    merchant_id = models.BigIntegerField()
    merchant_city = models.TextField(null=True)
    merchant_state = models.TextField(null=True)
    mcc = models.SmallIntegerField(null=True)
    errors = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "transactions"
