from django.conf import settings
from django.core.management.base import BaseCommand

from search_engine.services.crawler import crawl_pureportal
from search_engine.services.indexer import build_inverted_index


class Command(BaseCommand):
    help = "Run crawl then rebuild inverted index (safe for weekly cron)."

    def add_arguments(self, parser):
        parser.add_argument("--start-url", default=settings.START_URL)

    def handle(self, *args, **options):
        start_url = options["start_url"]
        r = crawl_pureportal(start_url)
        b = build_inverted_index()
        self.stdout.write(
            self.style.SUCCESS(
                "Crawl+Index done. "
                f"pages_fetched={r.pages_fetched} errors={r.errors} "
                f"corpus={b.corpus_size} vocab={b.vocab_size} path={b.index_path}"
            )
        )
