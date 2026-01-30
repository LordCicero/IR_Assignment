from pathlib import Path

from django.conf import settings
from django.test import TestCase

from text_mining.services import predict, train_models


class TextMiningPipelineTests(TestCase):
    def test_train_and_predict(self):
        settings.DATASETS_DIR.mkdir(parents=True, exist_ok=True)
        csv_path = settings.DATASETS_DIR / "_tiny.csv"
        csv_path.write_text(
            "text,label\n"
            "Profit increased this quarter,Business\n"
            "Stocks fell after earnings,Business\n"
            "The film won awards,Entertainment\n"
            "The actor starred in a series,Entertainment\n"
            "Regular exercise improves health,Health\n"
            "A new vaccine reduces disease risk,Health\n",
            encoding="utf-8",
        )
        metrics = train_models(Path(csv_path))
        self.assertIn("model_path", metrics)

        out = predict("The company announced a merger and higher revenue")
        self.assertIn("nb_label", out)
        self.assertIn("cluster", out)
