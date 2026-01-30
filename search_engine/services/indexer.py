from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

from search_engine.models import IndexMeta, Publication
from search_engine.services.preprocess import preprocess_text


@dataclass
class BuiltIndex:
    index_path: Path
    corpus_size: int
    vocab_size: int


def _ensure_dirs() -> None:
    settings.INDEX_DIR.mkdir(parents=True, exist_ok=True)


def build_inverted_index() -> BuiltIndex:
    """Build a classic inverted index with TF and IDF.

    Stored on disk as JSON:
    - lexicon: token -> df
    - postings: token -> [[doc_id, tf], ...]
    - doc_norms: doc_id -> L2 norm of tf-idf vector

    Publication metadata remains in SQLite.
    """

    _ensure_dirs()
    pubs = list(Publication.objects.all().only("id", "title", "authors_text", "abstract"))
    N = len(pubs)

    postings: dict[str, list[list[int]]] = {}
    df: dict[str, int] = {}
    doc_tf: dict[int, dict[str, int]] = {}

    for p in pubs:
        tokens = preprocess_text(f"{p.title} {p.authors_text} {p.abstract}")
        tf: dict[str, int] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        doc_tf[p.id] = tf
        for t in tf.keys():
            df[t] = df.get(t, 0) + 1

    for doc_id, tf in doc_tf.items():
        for term, count in tf.items():
            postings.setdefault(term, []).append([doc_id, count])

    # Precompute doc norms using tf-idf weights.
    doc_norms: dict[str, float] = {}
    for doc_id, tf in doc_tf.items():
        s = 0.0
        for term, count in tf.items():
            term_df = df.get(term, 1)
            idf = math.log((N + 1) / (term_df + 1)) + 1.0
            w = (1.0 + math.log(count)) * idf
            s += w * w
        doc_norms[str(doc_id)] = math.sqrt(s) if s > 0 else 1.0

    payload = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "corpus_size": N,
        "lexicon": df,
        "postings": postings,
        "doc_norms": doc_norms,
    }

    out_path = settings.INDEX_DIR / "index.json"
    out_path.write_text(json.dumps(payload), encoding="utf-8")

    meta, _ = IndexMeta.objects.get_or_create(id=1)
    meta.last_built_at = datetime.now(timezone.utc)
    meta.corpus_size = N
    meta.index_path = str(out_path)
    meta.save()

    return BuiltIndex(index_path=out_path, corpus_size=N, vocab_size=len(df))


def load_index() -> dict | None:
    path = settings.INDEX_DIR / "index.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
