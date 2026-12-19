"""Small statistics helpers. Standard library only. Missing values are None and are never treated as zero."""
import math


def wilson(k: int, n: int, z: float = 1.96):
    """Wilson score interval for a proportion; None when n == 0. Small n gives wide intervals by design."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def stdev(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def percentile(xs, q: float):
    """Linear-interpolated percentile (q in 0..100) of the non-None values; None when empty."""
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def latency_summary(xs):
    """p50 always (n>=1); p90 only from n>=10 and p95 only from n>=20 values: below that they are not reported."""
    xs = [x for x in xs if x is not None]
    n = len(xs)
    return {"n": n, "p50": percentile(xs, 50), "p90": percentile(xs, 90) if n >= 10 else None,
            "p95": percentile(xs, 95) if n >= 20 else None, "max": max(xs) if xs else None}


def cost_usd(tokens, pricing):
    """tokens {input, output} (None if the provider reported none); pricing {input_per_mtok, output_per_mtok}. None if either is unknown."""
    if not tokens or tokens.get("input") is None or tokens.get("output") is None or not pricing:
        return None
    pi, po = pricing.get("input_per_mtok"), pricing.get("output_per_mtok")
    if pi is None or po is None:
        return None
    return tokens["input"] * pi / 1e6 + tokens["output"] * po / 1e6
