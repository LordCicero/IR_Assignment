from django.test import TestCase

from search_engine.models import Publication
from search_engine.services.indexer import build_inverted_index
from search_engine.services.preprocess import preprocess_text
from search_engine.services.query import search


class PreprocessTests(TestCase):
    def test_preprocess_basic(self):
        toks = preprocess_text("Running runners ran in the running")
        self.assertTrue("run" in toks or "runn" in toks)
        self.assertFalse("the" in toks)


class IndexQueryTests(TestCase):
    def setUp(self):
        Publication.objects.create(
            title="Deep learning for health analytics",
            year=2023,
            authors_text="Alice Smith",
            publication_url="https://example.test/en/publications/1/",
        )
        Publication.objects.create(
            title="Business strategy and market analysis",
            year=2022,
            authors_text="Bob Jones",
            publication_url="https://example.test/en/publications/2/",
        )
        build_inverted_index()

    def test_search_ranks_reasonably(self):
        hits, missing = search("health analytics")
        self.assertFalse(missing)
        self.assertGreaterEqual(len(hits), 1)
        self.assertIn("health", hits[0].publication.title.lower())
