"""
Phase 3, step 3: cosine similarity, plain Python, no numpy.
"""

import math


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot_product = sum(x * y for x, y in zip(a, b))
    magnitude_a = math.sqrt(sum(x * x for x in a))
    magnitude_b = math.sqrt(sum(y * y for y in b))
    return dot_product / (magnitude_a * magnitude_b)


if __name__ == "__main__":
    identical = cosine_similarity([1, 2, 3], [1, 2, 3])
    orthogonal = cosine_similarity([1, 0], [0, 1])
    opposite = cosine_similarity([1, 1], [-1, -1])

    print(f"Identical vectors: {identical}")  # expect 1.0
    print(f"Orthogonal vectors: {orthogonal}")  # expect 0.0
    print(f"Opposite vectors: {opposite}")  # expect -1.0
