from django.contrib import admin

from .models import CrawlState, IndexMeta, Publication


@admin.register(Publication)
class PublicationAdmin(admin.ModelAdmin):
    list_display = ("title", "year", "publication_url", "crawled_at")
    search_fields = ("title", "authors_text", "publication_url")
    list_filter = ("year",)


admin.site.register(CrawlState)
admin.site.register(IndexMeta)

# Register your models here.
