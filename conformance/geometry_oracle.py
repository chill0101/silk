"""Optional independent check. Shapely is only used in this test."""

import math
import random
from shapely.geometry import Polygon
from silu.spatial import area, distance, intersection

rng = random.Random(281)


def polygon():
    n = rng.randrange(4, 20)
    x, y = rng.uniform(-80, 80), rng.uniform(-80, 80)
    points = []
    for i in range(n):
        angle = math.tau * (i + rng.uniform(0, 0.5)) / n
        radius = rng.uniform(8, 90)
        points.append((x + math.cos(angle) * radius, y + math.sin(angle) * radius))
    if rng.choice([True, False]):
        points.reverse()
    return points


max_error = [0.0, 0.0, 0.0]
for _ in range(600):
    a, b = polygon(), polygon()
    p, q = Polygon(a), Polygon(b)
    assert p.is_valid and q.is_valid
    pairs = [
        (area(a), p.area),
        (distance(a, b), p.distance(q)),
        (intersection(a, b, lambda _: None), p.intersection(q).area),
    ]
    for i, (actual, expected) in enumerate(pairs):
        max_error[i] = max(max_error[i], abs(actual - expected))
        assert abs(actual - expected) < 1e-6, (a, b, actual, expected)
print("600 polygon pairs compared with GEOS. Max absolute errors", max_error)
