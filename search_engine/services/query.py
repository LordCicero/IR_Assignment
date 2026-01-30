from __future__ import annotations

import math
from dataclasses import dataclass

from search_engine.models import Publication
from search_engine.services.indexer import load_index
from search_engine.services.preprocess import preprocess_text


@dataclass
class SearchHit:
    publication: Publication
    score: float


def search(query: str, k: int = 20) -> tuple[list[SearchHit], bool]:
    idx = load_index()
    if not idx:
        return ([], True)

    df: dict[str, int] = idx.get("lexicon", {})
    postings: dict[str, list[list[int]]] = idx.get("postings", {})
    doc_norms: dict[str, float] = idx.get("doc_norms", {})
    N: int = int(idx.get("corpus_size", 0) or 0)
    if N <= 0:
        return ([], True)

    q_tokens = preprocess_text(query)
    if not q_tokens:
        return ([], False)

    q_tf: dict[str, int] = {}
    for t in q_tokens:
        q_tf[t] = q_tf.get(t, 0) + 1

    q_vec: dict[str, float] = {}
    q_norm = 0.0
    for term, count in q_tf.items():
        term_df = int(df.get(term, 0) or 0)
        if term_df <= 0:
            continue
        idf = math.log((N + 1) / (term_df + 1)) + 1.0
        wq = (1.0 + math.log(count)) * idf
        q_vec[term] = wq
        q_norm += wq * wq
    q_norm = math.sqrt(q_norm) if q_norm > 0 else 1.0

    scores: dict[int, float] = {}
    for term, wq in q_vec.items():
        term_df = int(df.get(term, 1) or 1)
        idf = math.log((N + 1) / (term_df + 1)) + 1.0
        for doc_id, tf in postings.get(term, []):
            wd = (1.0 + math.log(tf)) * idf
            scores[doc_id] = scores.get(doc_id, 0.0) + wq * wd

    # cosine normalize
    for doc_id in list(scores.keys()):
        dn = float(doc_norms.get(str(doc_id), 1.0) or 1.0)
        scores[doc_id] = scores[doc_id] / (dn * q_norm)

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:k]
    pubs = Publication.objects.in_bulk([doc_id for doc_id, _ in ranked])
    hits: list[SearchHit] = []
    for doc_id, score in ranked:
        p = pubs.get(doc_id)
        if p:
            hits.append(SearchHit(publication=p, score=float(score)))
    return (hits, False)
