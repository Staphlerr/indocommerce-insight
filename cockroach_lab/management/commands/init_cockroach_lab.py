import uuid
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand

from cockroach_lab.models import Account


class Command(BaseCommand):
    help = "Create lab_* tables and four simulated accounts. Existing balances are preserved."

    def handle(self, *args, **options):
        call_command("migrate", "cockroach_lab", interactive=False, stdout=self.stdout)
        created = 0
        for letter in "ABCD":
            _, is_new = Account.objects.get_or_create(
                id=uuid.uuid5(uuid.NAMESPACE_URL, f"cockroach-lab-account-{letter}"),
                defaults={"label": f"Account {letter}", "balance": Decimal("1000"), "initial_balance": Decimal("1000")},
            )
            created += is_new
        self.stdout.write(self.style.SUCCESS(f"Lab ready. Created {created} accounts; existing balances unchanged."))
