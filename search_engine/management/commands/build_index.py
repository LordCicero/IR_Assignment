from django.core.management.base import BaseCommand

from search_engine.services.indexer import build_inverted_index


class Command(BaseCommand):
    help = "Build an on-disk inverted index (JSON) from publications in SQLite."

    def handle(self, *args, **options):
        b = build_inverted_index()
        self.stdout.write(
            self.style.SUCCESS(
                f"Index built. corpus={b.corpus_size} vocab={b.vocab_size} path={b.index_path}"
            )
        )
