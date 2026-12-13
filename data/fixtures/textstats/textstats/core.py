from __future__ import annotations


def tokenize(text: str) -> list[str]:
    return [token for token in text.lower().split() if token.strip()]


def word_counts(tokens: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def top_k(tokens: list[str], k: int) -> list[tuple[str, int]]:
    if k <= 0:
        return []
    counts = word_counts(tokens)
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return ranked[:k]


def median(numbers: list[float]) -> float:
    if not numbers:
        raise ValueError("median of empty sequence")
    ordered = sorted(numbers)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 0:
        return (ordered[middle - 1] + ordered[middle]) / 2
    return ordered[middle]


def mean(numbers: list[float]) -> float:
    if len(numbers) == 0:
        raise ValueError("mean of empty sequence")
    return sum(numbers) / len(numbers)


def stdev(numbers: list[float]) -> float:
    if len(numbers) < 2:
        raise ValueError("stdev needs at least two values")
    average = mean(numbers)
    variance = sum((value - average) ** 2 for value in numbers) / (len(numbers) - 1)
    return variance ** 0.5
