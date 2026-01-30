from __future__ import annotations

import csv
import json
import pickle
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

from search_engine.services.preprocess import STOPWORDS
from text_mining.ml import KMeans as PyKMeans
from text_mining.ml import MultinomialNB as PyMultinomialNB
from text_mining.ml import Vectorizer as PyVectorizer


def _sklearn_available() -> bool:
    try:
        import sklearn  # noqa: F401
        import joblib  # noqa: F401

        return True
    except Exception:
        return False


@dataclass
class Dataset:
    texts: list[str]
    labels: list[str]


def ensure_dirs() -> None:
    settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    settings.DATASETS_DIR.mkdir(parents=True, exist_ok=True)


def load_csv_dataset(path: Path) -> Dataset:
    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV missing header")
        cols = {c.strip().lower() for c in reader.fieldnames}
        if not {"text", "label"}.issubset(cols):
            raise ValueError("CSV must have columns: text,label")
        for row in reader:
            text = (row.get("text") or row.get("Text") or "").strip()
            label = (row.get("label") or row.get("Label") or "").strip()
            if text and label:
                texts.append(text)
                labels.append(label)

    if len(texts) < 3:
        raise ValueError("Dataset too small")
    return Dataset(texts=texts, labels=labels)


def _stratified_split(texts: list[str], labels: list[str], test_ratio: float = 0.25, seed: int = 42):
    """Tiny stratified split without sklearn."""

    from collections import defaultdict

    rng = __import__("random").Random(seed)
    by_label = defaultdict(list)
    for t, y in zip(texts, labels):
        by_label[y].append(t)

    X_train, y_train, X_test, y_test = [], [], [], []
    for y, ts in by_label.items():
        ts = list(ts)
        rng.shuffle(ts)
        n_test = max(1, int(round(len(ts) * test_ratio)))
        test = ts[:n_test]
        train = ts[n_test:]
        if not train:
            train = test
        X_test.extend(test)
        y_test.extend([y] * len(test))
        X_train.extend(train)
        y_train.extend([y] * len(train))

    return X_train, X_test, y_train, y_test


def train_models(dataset_path: Path) -> dict:
    ensure_dirs()
    ds = load_csv_dataset(dataset_path)

    if _sklearn_available():
        return _train_models_sklearn(ds, dataset_path)

    use_holdout = len(ds.texts) >= 30
    if use_holdout:
        X_train, X_test, y_train, y_test = _stratified_split(ds.texts, ds.labels)
    else:
        X_train, y_train = ds.texts, ds.labels
        X_test, y_test = ds.texts, ds.labels

    vec = PyVectorizer.fit(ds.texts, stopwords=STOPWORDS)

    Xtr_counts = vec.transform_counts(X_train, stopwords=STOPWORDS)
    Xte_counts = vec.transform_counts(X_test, stopwords=STOPWORDS)

    nb = PyMultinomialNB.fit(Xtr_counts, y_train, alpha=1.0)
    pred = nb.predict(Xte_counts)
    acc = sum(1 for a, b in zip(pred, y_test) if a == b) / max(1, len(y_test))

    # KMeans on TF-IDF vectors.
    X_all_tfidf = vec.transform_tfidf(ds.texts, stopwords=STOPWORDS)
    km = PyKMeans.fit(X_all_tfidf, k=3, seed=42, iters=25)
    clusters = km.predict(X_all_tfidf)

    # cluster -> label majority vote
    from collections import Counter

    cluster_to_label: dict[int, str] = {}
    for c in range(km.k):
        labels_in = [y for y, cc in zip(ds.labels, clusters) if cc == c]
        if labels_in:
            cluster_to_label[c] = Counter(labels_in).most_common(1)[0][0]
        else:
            cluster_to_label[c] = "(empty)"

    artifact = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "vectorizer": vec,
        "naive_bayes": nb,
        "kmeans": km,
        "cluster_to_label": cluster_to_label,
    }

    out_path = settings.MODELS_DIR / "text_mining.pkl"
    out_path.write_bytes(pickle.dumps(artifact))

    # Simple report (enough for viva; avoid large formatting).
    per_label = {}
    for y in sorted(set(y_test)):
        tot = sum(1 for yy in y_test if yy == y)
        cor = sum(1 for yy, pp in zip(y_test, pred) if yy == y and pp == y)
        per_label[y] = {"accuracy": (cor / tot) if tot else 0.0, "support": tot}

    metrics = {
        "model_path": str(out_path),
        "num_docs": len(ds.texts),
        "nb_accuracy": float(acc),
        "nb_per_label": per_label,
        "cluster_to_label": cluster_to_label,
        "used_holdout": bool(use_holdout),
        "engine": "pure_python",
    }

    return metrics


def load_models() -> dict | None:
    joblib_path = settings.MODELS_DIR / "text_mining.joblib"
    if joblib_path.exists() and _sklearn_available():
        import joblib

        return joblib.load(joblib_path)

    pkl_path = settings.MODELS_DIR / "text_mining.pkl"
    if pkl_path.exists():
        return pickle.loads(pkl_path.read_bytes())
    return None


def predict(text: str) -> dict:
    artifact = load_models()
    if not artifact:
        raise RuntimeError("Model not trained yet")

    vec = artifact["vectorizer"]
    nb = artifact["naive_bayes"]
    km = artifact["kmeans"]
    mapping: dict[int, str] = artifact.get("cluster_to_label", {})

    # sklearn path
    if artifact.get("engine") == "sklearn":
        X = vec.transform([text])
        nb_label = str(nb.predict(X)[0])
        probs = nb.predict_proba(X)[0]
        nb_prob = {str(c): float(p) for c, p in zip(nb.classes_, probs)}
        cluster = int(km.predict(X)[0])
    else:
        x_counts = vec.transform_counts([text], stopwords=STOPWORDS)[0]
        nb_label = nb.predict([x_counts])[0]
        nb_prob = nb.predict_proba([x_counts])[0]

        x_tfidf = vec.transform_tfidf([text], stopwords=STOPWORDS)[0]
        cluster = int(km.predict([x_tfidf])[0])

    return {
        "nb_label": nb_label,
        "nb_probabilities": nb_prob,
        "cluster": int(cluster),
        "cluster_label": mapping.get(int(cluster), "(unmapped)"),
    }


def _train_models_sklearn(ds: Dataset, dataset_path: Path) -> dict:
    import joblib
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics import accuracy_score, classification_report
    from sklearn.model_selection import train_test_split
    from sklearn.naive_bayes import MultinomialNB

    use_holdout = len(ds.texts) >= 30
    if use_holdout:
        X_train, X_test, y_train, y_test = train_test_split(
            ds.texts, ds.labels, test_size=0.25, random_state=42, stratify=ds.labels
        )
    else:
        X_train, y_train = ds.texts, ds.labels
        X_test, y_test = ds.texts, ds.labels

    vec = TfidfVectorizer(lowercase=True, stop_words="english", ngram_range=(1, 2), min_df=1, max_df=0.9)
    Xtr = vec.fit_transform(X_train)
    Xte = vec.transform(X_test)

    nb = MultinomialNB()
    nb.fit(Xtr, y_train)
    pred = nb.predict(Xte)
    acc = float(accuracy_score(y_test, pred))
    report = classification_report(y_test, pred, zero_division=0)

    X_all = vec.transform(ds.texts)
    km = KMeans(n_clusters=3, random_state=42, n_init="auto")
    km.fit(X_all)

    # cluster -> label majority vote
    from collections import Counter

    clusters = km.predict(X_all)
    cluster_to_label: dict[int, str] = {}
    for c in range(3):
        labels_in = [y for y, cc in zip(ds.labels, clusters) if int(cc) == c]
        cluster_to_label[c] = Counter(labels_in).most_common(1)[0][0] if labels_in else "(empty)"

    artifact = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "engine": "sklearn",
        "vectorizer": vec,
        "naive_bayes": nb,
        "kmeans": km,
        "cluster_to_label": cluster_to_label,
        "dataset_path": str(dataset_path),
    }
    out_path = settings.MODELS_DIR / "text_mining.joblib"
    joblib.dump(artifact, out_path)

    return {
        "model_path": str(out_path),
        "num_docs": len(ds.texts),
        "nb_accuracy": acc,
        "nb_report": report,
        "cluster_to_label": cluster_to_label,
        "used_holdout": bool(use_holdout),
        "engine": "sklearn",
    }


def write_dataset_template() -> Path:
    ensure_dirs()
    path = settings.DATASETS_DIR / "dataset_template.csv"
    if not path.exists():
        path.write_text("text,label,source_url\n", encoding="utf-8")
    return path
