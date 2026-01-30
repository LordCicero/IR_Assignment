from django.db import models


class TextMiningState(models.Model):
    last_trained_at = models.DateTimeField(null=True, blank=True)
    dataset_path = models.TextField(blank=True)
    num_docs = models.IntegerField(default=0)
    metrics_json = models.TextField(blank=True, default="{}")


# Create your models here.
