from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    return [m.group(0).lower() for m in _TOKEN_RE.finditer(text or "")]


def l2_norm(vec: dict[str, float]) -> float:
    s = 0.0
    for v in vec.values():
        s += v * v
    return math.sqrt(s) if s > 0 else 1.0


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = 0.0
    for k, va in a.items():
        vb = b.get(k)
        if vb is not None:
            dot += va * vb
    return dot / (l2_norm(a) * l2_norm(b))


@dataclass
class Vectorizer:
    vocab: dict[str, int]
    idf: dict[str, float]

    @classmethod
    def fit(cls, texts: list[str], stopwords: set[str] | None = None) -> "Vectorizer":
        stopwords = stopwords or set()
        df: dict[str, int] = {}
        for t in texts:
            seen = set()
            for tok in tokenize(t):
                if tok in stopwords:
                    continue
                seen.add(tok)
            for tok in seen:
                df[tok] = df.get(tok, 0) + 1
        vocab = {t: i for i, t in enumerate(sorted(df.keys()))}
        N = max(1, len(texts))
        idf = {t: math.log((N + 1) / (df_t + 1)) + 1.0 for t, df_t in df.items()}
        return cls(vocab=vocab, idf=idf)

    def transform_tfidf(self, texts: list[str], stopwords: set[str] | None = None) -> list[dict[str, float]]:
        stopwords = stopwords or set()
        out: list[dict[str, float]] = []
        for t in texts:
            tf: dict[str, int] = {}
            for tok in tokenize(t):
                if tok in stopwords:
                    continue
                if tok in self.vocab:
                    tf[tok] = tf.get(tok, 0) + 1
            vec: dict[str, float] = {}
            for tok, c in tf.items():
                vec[tok] = (1.0 + math.log(c)) * self.idf.get(tok, 1.0)
            out.append(vec)
        return out

    def transform_counts(self, texts: list[str], stopwords: set[str] | None = None) -> list[dict[str, int]]:
        stopwords = stopwords or set()
        out: list[dict[str, int]] = []
        for t in texts:
            tf: dict[str, int] = {}
            for tok in tokenize(t):
                if tok in stopwords:
                    continue
                if tok in self.vocab:
                    tf[tok] = tf.get(tok, 0) + 1
            out.append(tf)
        return out


@dataclass
class KMeans:
    k: int
    centroids: list[dict[str, float]]

    @classmethod
    def fit(cls, vectors: list[dict[str, float]], k: int, seed: int = 42, iters: int = 25) -> "KMeans":
        rng = random.Random(seed)
        if len(vectors) < k:
            raise ValueError("Not enough documents for k clusters")
        centroids = [dict(v) for v in rng.sample(vectors, k)]

        for _ in range(iters):
            assignments = [cls._closest(v, centroids) for v in vectors]
            new_centroids: list[dict[str, float]] = [dict() for _ in range(k)]
            counts = [0] * k

            for v, c in zip(vectors, assignments):
                counts[c] += 1
                acc = new_centroids[c]
                for term, w in v.items():
                    acc[term] = acc.get(term, 0.0) + w

            for i in range(k):
                if counts[i] == 0:
                    new_centroids[i] = dict(rng.choice(vectors))
                    continue
                inv = 1.0 / counts[i]
                for term in list(new_centroids[i].keys()):
                    new_centroids[i][term] *= inv

            centroids = new_centroids

        return cls(k=k, centroids=centroids)

    @staticmethod
    def _closest(v: dict[str, float], centroids: list[dict[str, float]]) -> int:
        best_i = 0
        best_s = -1.0
        for i, c in enumerate(centroids):
            s = cosine(v, c)
            if s > best_s:
                best_s = s
                best_i = i
        return best_i

    def predict(self, vectors: list[dict[str, float]]) -> list[int]:
        return [self._closest(v, self.centroids) for v in vectors]


@dataclass
class MultinomialNB:
    classes: list[str]
    class_log_prior: dict[str, float]
    feature_log_prob: dict[str, dict[str, float]]
    vocab: set[str]

    @classmethod
    def fit(cls, vectors: list[dict[str, int]], labels: list[str], alpha: float = 1.0) -> "MultinomialNB":
        if len(vectors) != len(labels):
            raise ValueError("X/y length mismatch")

        classes = sorted(set(labels))
        class_counts = {c: 0 for c in classes}
        feat_counts: dict[str, dict[str, float]] = {c: {} for c in classes}
        vocab: set[str] = set()

        for v, y in zip(vectors, labels):
            class_counts[y] += 1
            for term, c in v.items():
                vocab.add(term)
                feat_counts[y][term] = feat_counts[y].get(term, 0.0) + float(c)

        n_docs = len(labels)
        class_log_prior = {c: math.log(class_counts[c] / n_docs) for c in classes}

        feature_log_prob: dict[str, dict[str, float]] = {c: {} for c in classes}
        V = max(1, len(vocab))
        for c in classes:
            total = sum(feat_counts[c].values())
            denom = total + alpha * V
            for term in vocab:
                num = feat_counts[c].get(term, 0.0) + alpha
                feature_log_prob[c][term] = math.log(num / denom)

        return cls(
            classes=classes,
            class_log_prior=class_log_prior,
            feature_log_prob=feature_log_prob,
            vocab=vocab,
        )

    def predict_proba(self, vectors: list[dict[str, int]]) -> list[dict[str, float]]:
        out: list[dict[str, float]] = []
        for v in vectors:
            scores = {}
            for c in self.classes:
                s = self.class_log_prior[c]
                flp = self.feature_log_prob[c]
                for term, cnt in v.items():
                    if term in self.vocab:
                        s += cnt * flp.get(term, -99.0)
                scores[c] = s
            # softmax
            m = max(scores.values())
            exps = {c: math.exp(scores[c] - m) for c in self.classes}
            z = sum(exps.values()) or 1.0
            out.append({c: exps[c] / z for c in self.classes})
        return out

    def predict(self, vectors: list[dict[str, int]]) -> list[str]:
        probas = self.predict_proba(vectors)
        return [max(p.items(), key=lambda x: x[1])[0] for p in probas]
