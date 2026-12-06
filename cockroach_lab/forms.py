from decimal import Decimal

from django import forms

from .models import Account


class TransferForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput)
    source = forms.ModelChoiceField(queryset=Account.objects.all(), empty_label=None)
    destination = forms.ModelChoiceField(queryset=Account.objects.all(), empty_label=None)
    amount = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("1000000"), initial=10)
    fail_after_debit = forms.BooleanField(required=False, label="Abort after debit (rollback experiment)")

    def clean(self):
        data = super().clean()
        if data.get("source") and data.get("source") == data.get("destination"):
            raise forms.ValidationError("Choose two different accounts.")
        return data


class WorkloadForm(forms.Form):
    kind = forms.ChoiceField(choices=[("concurrency", "Concurrent transfers"), ("failure", "Failure observation")])
    workers = forms.IntegerField(min_value=1, max_value=12, initial=4)
    requests = forms.IntegerField(min_value=2, max_value=200, initial=40, label="Requests (concurrency mode)")
    duration = forms.IntegerField(min_value=10, max_value=120, initial=30, label="Duration in seconds (failure mode)")
    hold_ms = forms.IntegerField(min_value=0, max_value=250, initial=25, label="Pause after debit (ms)")


class EventForm(forms.Form):
    kind = forms.ChoiceField(choices=[("stop", "Node stopped"), ("start", "Node started"), ("note", "Observation")])
    node = forms.RegexField(regex=r"^[A-Za-z0-9_.-]{0,40}$", required=False)
    note = forms.CharField(max_length=200, required=False)
