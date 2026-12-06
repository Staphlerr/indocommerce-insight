import uuid

from django.conf import settings
from django.db import DatabaseError
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_safe, require_POST, require_http_methods

from .forms import TransferForm, WorkloadForm, EventForm
from .models import Account, Attempt, Run, Event, QueryRow, Transfer
from .transfers import transfer_money
from .workloads import launch_run, totals
from .inspection import cluster_snapshot, prepare_query_sample, create_query_index, query_plan, historical_accounts, CockroachRequired


def context(page, title, description):
    return {"finance_mode": True, "lab_mode": True, "active_page": f"lab_{page}", "lab_title": title,
            "lab_description": description, "lab_error": ""}


SETUP_ERROR = "Lab tables or the database connection are unavailable. Keep both tunnels running and initialize the lab once with python manage.py init_cockroach_lab."


@require_http_methods(["GET", "POST"])
def transfers(request):
    data = context("transfers", "Transfer lab", "Move simulated credits and inspect atomic commit, rollback, and duplicate requests.")
    try:
        accounts = list(Account.objects.all())
        if len(accounts) < 2:
            data["lab_error"] = SETUP_ERROR
            return render(request, "lab/transfers.html", data, status=503)
        initial = {"request_id": uuid.uuid4(), "source": accounts[0].pk, "destination": accounts[1].pk}
        form = TransferForm(request.POST or None, initial=initial)
        if request.method == "POST" and form.is_valid():
            values = form.cleaned_data
            data["result"] = transfer_money(values["request_id"], values["source"].pk, values["destination"].pk,
                                             values["amount"], fail_after_debit=values["fail_after_debit"])
        data.update(form=form, accounts=list(Account.objects.all()), totals=totals(), attempts=list(Attempt.objects.filter(run__isnull=True)[:15]))
    except DatabaseError:
        data["lab_error"] = SETUP_ERROR
    return render(request, "lab/transfers.html", data, status=503 if data["lab_error"] else 200)


@require_http_methods(["GET", "POST"])
def workloads(request):
    data = context("workloads", "Workloads", "Run contended transfers, then compare retries, latency, and balance conservation.")
    form = WorkloadForm(request.POST or None)
    try:
        if request.method == "POST" and form.is_valid():
            if not settings.COCKROACH_LAB_RUNNER_ENABLED:
                form.add_error(None, "Background experiments are disabled in this environment.")
            elif Account.objects.count() < 2:
                form.add_error(None, "Initialize the lab accounts first.")
            else:
                try:
                    run = launch_run(form.cleaned_data)
                    return redirect("cockroach_lab:run", run_id=run.pk)
                except ValueError as exc:
                    form.add_error(None, str(exc))
        data.update(form=form, runs=list(Run.objects.exclude(kind="query")[:20]))
    except DatabaseError:
        data["lab_error"] = SETUP_ERROR
    return render(request, "lab/workloads.html", data, status=503 if data["lab_error"] else 200)


@require_safe
def run_detail(request, run_id):
    data = context("workloads", "Experiment run", "End-to-end measurements include the application, SSH tunnel, and database.")
    try:
        data.update(run=get_object_or_404(Run, pk=run_id), event_form=EventForm())
    except DatabaseError:
        data["lab_error"] = SETUP_ERROR
    return render(request, "lab/run.html", data, status=503 if data["lab_error"] else 200)


@require_safe
def run_status(request, run_id):
    try:
        run = get_object_or_404(Run, pk=run_id)
        state = run.state
        if state == "RUNNING" and (timezone.now() - run.heartbeat_at).total_seconds() > 120:
            state = "STALE"
        attempts = list(run.attempts.values("request_id", "status", "retries", "latency_ms", "sqlstate", "message", "created_at")[:50])
        events = list(run.events.order_by("created_at").values("kind", "node", "note", "created_at")[:50])
        return JsonResponse({"id": run.pk, "state": state, "summary": run.summary, "attempts": attempts, "events": events})
    except DatabaseError:
        return JsonResponse({"error": "Database unavailable; run status cannot currently be read."}, status=503)


@require_POST
def add_event(request, run_id):
    form = EventForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": "Enter a valid event and node name."}, status=400)
    try:
        run = get_object_or_404(Run, pk=run_id)
        event = Event.objects.create(run=run, **form.cleaned_data)
        return JsonResponse({"id": event.pk, "message": "Operator observation recorded. This does not execute or verify a node action."})
    except DatabaseError:
        return JsonResponse({"error": "Event was not recorded because the database is unavailable."}, status=503)


@require_safe
def request_status(request, request_id):
    try:
        row = Transfer.objects.filter(pk=request_id).values("request_id", "source_id", "destination_id", "amount", "created_at").first()
        return JsonResponse({"status": "COMMITTED" if row else "NOT_FOUND", "transfer": row,
                             "note": "A matching committed row confirms this request. NOT_FOUND does not rule out an in-flight transaction."})
    except DatabaseError:
        return JsonResponse({"status": "UNKNOWN", "error": "Database unavailable."}, status=503)


@require_safe
def cluster(request):
    data = context("cluster", "Cluster", "Inspect observed node metadata and a bounded list of table ranges.")
    try:
        data["snapshot"] = cluster_snapshot(request.GET.get("table", "transactions"))
    except (ValueError, CockroachRequired) as exc:
        data["lab_error"] = str(exc)
    except DatabaseError:
        data["lab_error"] = "Cluster metadata is unavailable. Check the SQL tunnel and metadata permissions."
    return render(request, "lab/cluster.html", data, status=503 if data["lab_error"] else 200)


@require_http_methods(["GET", "POST"])
def queries(request):
    data = context("queries", "Query lab", "Compare plans on a bounded copy of transaction data. Original dataset indexes are not changed.")
    try:
        if request.method == "POST":
            action = request.POST.get("action")
            if action == "sample":
                data["notice"] = f"Read {prepare_query_sample(int(request.POST.get('limit', 10000))):,} source rows; existing sample IDs were preserved."
            elif action == "index":
                create_query_index()
                data["notice"] = "Index lab_query_client_date is available. Run the same query again to compare."
            elif action == "explain":
                data["plan"] = query_plan(request.POST.get("client_id"))
            else:
                raise ValueError("Choose a supported query-lab action.")
        data.update(sample_count=QueryRow.objects.count(), clients=list(QueryRow.objects.order_by("client_id").values_list("client_id", flat=True).distinct()[:100]),
                    previous=list(Run.objects.filter(kind="query")[:5]))
    except (ValueError, TypeError, CockroachRequired) as exc:
        data["lab_error"] = str(exc)
    except DatabaseError:
        data["lab_error"] = "Query lab is unavailable. Initialize lab tables, verify the financial source tables, and check the CockroachDB connection."
    return render(request, "lab/queries.html", data, status=503 if data["lab_error"] else 200)


@require_safe
def history(request):
    data = context("history", "Historical reads", "Compare current simulated balances with a database snapshot from an earlier time.")
    try:
        seconds = int(request.GET.get("seconds", 30))
        data.update(history=historical_accounts(seconds), seconds=seconds)
    except (ValueError, TypeError, CockroachRequired) as exc:
        data["lab_error"] = str(exc)
    except DatabaseError:
        data["lab_error"] = "The historical snapshot could not be read. Check connectivity; the timestamp must be after table creation and within the database's GC retention window."
    return render(request, "lab/history.html", data, status=503 if data["lab_error"] else 200)
