from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from django.contrib import messages
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from text_mining.models import TextMiningState
from text_mining.services import predict, train_models, write_dataset_template


def dashboard(request: HttpRequest) -> HttpResponse:
    state, _ = TextMiningState.objects.get_or_create(id=1)
    template_path = write_dataset_template()

    if request.method == "POST":
        uploaded = request.FILES.get("dataset")
        if not uploaded:
            messages.error(request, "Upload a CSV dataset first.")
            return redirect("text_mining:dashboard")

        settings.DATASETS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = settings.DATASETS_DIR / "uploaded_dataset.csv"
        with out_path.open("wb") as f:
            for chunk in uploaded.chunks():
                f.write(chunk)

        try:
            metrics = train_models(out_path)
        except Exception as e:
            messages.error(request, f"Training failed: {e}")
            return redirect("text_mining:dashboard")

        state.last_trained_at = datetime.now(timezone.utc)
        state.dataset_path = str(out_path)
        state.num_docs = int(metrics.get("num_docs", 0) or 0)
        state.metrics_json = json.dumps(metrics)
        state.save()
        messages.info(request, f"Training finished. NB accuracy={metrics.get('nb_accuracy'):.3f}")
        return redirect("text_mining:dashboard")

    metrics = {}
    try:
        metrics = json.loads(state.metrics_json or "{}")
    except Exception:
        metrics = {}

    return render(
        request,
        "text_mining/dashboard.html",
        {
            "state": state,
            "metrics": metrics,
            "template_path": str(template_path),
        },
    )


def test_input(request: HttpRequest) -> HttpResponse:
    state, _ = TextMiningState.objects.get_or_create(id=1)
    text = ""
    result = None
    error = ""

    if request.method == "POST":
        text = (request.POST.get("text") or "").strip()
        if not text:
            error = "Enter some text to classify/cluster."
        else:
            try:
                result = predict(text)
            except Exception as e:
                error = str(e)

    return render(
        request,
        "text_mining/test_input.html",
        {
            "state": state,
            "text": text,
            "result": result,
            "error": error,
        },
    )
