"""Ranked-retrieval metrics over deterministic labels (a set of relevant keys per query). Standard library only."""
import math


def recall_at_k(ranked, relevant, k):
    return None if not relevant else len(set(ranked[:k]) & set(relevant)) / len(set(relevant))


def precision_at_k(ranked, relevant, k):
    top = ranked[:k]
    return None if not top else len([x for x in top if x in set(relevant)]) / len(top)


def mrr(ranked, relevant):
    if not relevant:
        return None
    for i, x in enumerate(ranked, 1):
        if x in set(relevant):
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked, relevant, k):
    rel = set(relevant)
    if not rel:
        return None
    dcg = sum(1.0 / math.log2(i + 1) for i, x in enumerate(ranked[:k], 1) if x in rel)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(rel)) + 1))
    return dcg / idcg


def summarize(queries, k):
    """queries: [(ranked_keys, relevant_keys)] -> macro averages."""
    def avg(f):
        v = [f(r, rel) for r, rel in queries]
        v = [x for x in v if x is not None]
        return round(sum(v) / len(v), 4) if v else None
    return {"k": k, "n_queries": len(queries), "recall": avg(lambda r, rel: recall_at_k(r, rel, k)), "precision": avg(lambda r, rel: precision_at_k(r, rel, k)),
            "mrr": avg(mrr), "ndcg": avg(lambda r, rel: ndcg_at_k(r, rel, k))}
