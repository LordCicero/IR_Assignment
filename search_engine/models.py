import hashlib
import json

from django.db import models


class Publication(models.Model):
    title = models.CharField(max_length=500)
    year = models.IntegerField(null=True, blank=True)
    authors_text = models.TextField(blank=True)
    abstract = models.TextField(blank=True)
    publication_url = models.URLField(unique=True)

    # Stored as JSON list of URLs in DB for portability.
    author_profile_urls_json = models.TextField(blank=True, default="[]")

    crawled_at = models.DateTimeField(auto_now=True)
    source_hash = models.CharField(max_length=40, unique=True, editable=False)

    class Meta:
        ordering = ["-year", "title"]

    def save(self, *args, **kwargs):
        if not self.source_hash:
            self.source_hash = hashlib.sha1(self.publication_url.encode("utf-8")).hexdigest()
        return super().save(*args, **kwargs)

    @property
    def author_profile_urls(self):
        try:
            data = json.loads(self.author_profile_urls_json or "[]")
            if isinstance(data, list):
                return [str(x) for x in data]
        except Exception:
            pass
        return []

    def set_author_profile_urls(self, urls):
        self.author_profile_urls_json = json.dumps(list(dict.fromkeys(urls)))


class CrawlState(models.Model):
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    pages_fetched = models.IntegerField(default=0)
    errors_count = models.IntegerField(default=0)
    last_error = models.TextField(blank=True)


class IndexMeta(models.Model):
    last_built_at = models.DateTimeField(null=True, blank=True)
    corpus_size = models.IntegerField(default=0)
    index_path = models.TextField(blank=True)


# Create your models here.
