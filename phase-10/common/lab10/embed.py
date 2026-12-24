"""Deterministic hashed bag-of-words embedding: a TEST FIXTURE, not a semantic model.

It matches exact tokens only (no stemming, no synonyms), so it can show retrieval MECHANICS (scoping, ranking, deletion, budgets) but
says nothing about semantic retrieval quality. The same function is copied into the isolated Mem0 bridge so both engines rank with the
same vectors. Dimension 1024, tokens [a-z0-9]+ lowercased, crc32 bucket, count weight, L2 normalised.
"""
import math
import re
import zlib

DIMS = 1024
_TOK = re.compile(r"[a-z0-9]+")


def embed_text(text: str) -> list[float]:
    v = [0.0] * DIMS
    for t in _TOK.findall((text or "").lower()):
        v[zlib.crc32(t.encode()) % DIMS] += 1.0
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else v


def embed_many(texts: list[str]) -> list[list[float]]:
    return [embed_text(t) for t in texts]


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))
