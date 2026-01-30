from django.contrib import messages
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from search_engine.models import CrawlState, IndexMeta, Publication
from search_engine.services.crawler import crawl_pureportal
from search_engine.services.indexer import build_inverted_index, load_index
from search_engine.services.query import search


def home(request: HttpRequest) -> HttpResponse:
    pub_count = Publication.objects.count()
    idx = load_index()
    return render(
        request,
        "search_engine/home.html",
        {
            "pub_count": pub_count,
            "index_built": bool(idx),
        },
    )


def results(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    hits, missing = ([], False)
    if q:
        hits, missing = search(q, k=25)
    return render(
        request,
        "search_engine/results.html",
        {
            "q": q,
            "results": hits,
            "index_missing": missing,
        },
    )


def status(request: HttpRequest) -> HttpResponse:
    crawl, _ = CrawlState.objects.get_or_create(id=1)
    index, _ = IndexMeta.objects.get_or_create(id=1)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "crawl":
            r = crawl_pureportal(settings.START_URL)
            messages.info(request, f"Crawl finished: pages={r.pages_fetched} errors={r.errors}")
        elif action == "build_index":
            b = build_inverted_index()
            messages.info(
                request,
                f"Index built: corpus={b.corpus_size} vocab={b.vocab_size} path={b.index_path}",
            )
        elif action == "crawl_and_index":
            r = crawl_pureportal(settings.START_URL)
            b = build_inverted_index()
            messages.info(
                request,
                f"Crawl+Index finished: pages={r.pages_fetched} pubs={Publication.objects.count()} corpus={b.corpus_size}",
            )
        else:
            messages.error(request, "Unknown action")
        return redirect("search_engine:status")

    return render(
        request,
        "search_engine/status.html",
        {
            "start_url": settings.START_URL,
            "pub_count": Publication.objects.count(),
            "crawl": crawl,
            "index": index,
        },
    )


def demo(request: HttpRequest) -> HttpResponse:
    return render(request, "search_engine/demo.html")
