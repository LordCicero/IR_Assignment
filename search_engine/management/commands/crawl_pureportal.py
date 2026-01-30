from django.conf import settings
from django.core.management.base import BaseCommand

from search_engine.services.crawler import crawl_pureportal


class Command(BaseCommand):
    help = "Polite BFS crawl of Coventry PurePortal (org -> people -> publications)."

    def add_arguments(self, parser):
        parser.add_argument("--start-url", default=settings.START_URL)

    def handle(self, *args, **options):
        start_url = options["start_url"]
        r = crawl_pureportal(start_url)
        self.stdout.write(
            self.style.SUCCESS(
                f"Crawl done. pages_fetched={r.pages_fetched} errors={r.errors} pubs_upserted={r.publications_upserted}"
            )
        )
