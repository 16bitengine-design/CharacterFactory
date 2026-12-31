"""Geometry-only skin-weight helpers; intentionally anatomy-agnostic.

Weights are a spatial heuristic based on distance to deform-bone segments. They
are a starting point for review, not an automatic anatomy/semantic skinning
solution.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def _vec3(value: Sequence[float], field: str) -> tuple[float, float, float]:
    if len(value) != 3:
        raise ValueError(f"{field} must contain exactly three coordinates.")
    result = tuple(float(v) for v in value)
    if not all(math.isfinite(v) for v in result):
        raise ValueError(f"{field} must contain only finite coordinates.")
    return result


def point_segment_distance(
    point: Sequence[float], head: Sequence[float], tail: Sequence[float]
) -> float:
    """Return Euclidean distance from a point to the closest point on a segment."""
    p = _vec3(point, "point")
    a = _vec3(head, "head")
    b = _vec3(tail, "tail")
    ab = tuple(b[i] - a[i] for i in range(3))
    ap = tuple(p[i] - a[i] for i in range(3))
    length_sq = sum(v * v for v in ab)
    if length_sq <= 1e-16:
        raise ValueError("Bone segment must have non-zero length.")
    t = max(0.0, min(1.0, sum(ap[i] * ab[i] for i in range(3)) / length_sq))
    closest = tuple(a[i] + t * ab[i] for i in range(3))
    return math.sqrt(sum((p[i] - closest[i]) ** 2 for i in range(3)))


def nearest_segment_weights(
    point: Sequence[float],
    bones: Iterable[Mapping[str, Any]],
    *,
    max_influences: int = 4,
    falloff_power: float = 2.0,
    max_distance: float | None = None,
    allowed_bones: Iterable[str] | None = None,
) -> dict[str, float]:
    """Compute normalized inverse-distance weights for nearest deform bones."""
    if not isinstance(max_influences, int) or max_influences < 1:
        raise ValueError("max_influences must be a positive integer.")
    if not math.isfinite(falloff_power) or falloff_power <= 0:
        raise ValueError("falloff_power must be finite and greater than zero.")
    if max_distance is not None and (not math.isfinite(max_distance) or max_distance <= 0):
        raise ValueError("max_distance must be finite and greater than zero when supplied.")
    allowed = None if allowed_bones is None else set(allowed_bones)
    if allowed is not None and (not allowed or not all(isinstance(name, str) and name for name in allowed)):
        raise ValueError("allowed_bones must contain at least one non-empty bone name.")
    distances = []
    seen_names = set()
    deform_names = set()
    for bone in bones:
        if not isinstance(bone.get("name"), str) or not bone["name"]:
            raise ValueError("Every deform bone must have a non-empty name.")
        name = bone["name"]
        if name in seen_names:
            raise ValueError(f"Duplicate bone name: {name}")
        seen_names.add(name)
        if not bone.get("deform", True):
            continue
        deform_names.add(name)
        if allowed is not None and name not in allowed:
            continue
        distance = point_segment_distance(point, bone["head"], bone["tail"])
        distances.append((distance, bone["name"]))
    if allowed is not None:
        missing = allowed - seen_names
        if missing:
            raise ValueError("Unknown allowed bone name(s): " + ", ".join(sorted(missing)))
        non_deform = allowed - deform_names
        if non_deform:
            raise ValueError("Allowed bone(s) are not deform bones: " + ", ".join(sorted(non_deform)))
    if not distances:
        raise ValueError("Rig has no deform bones available for skinning.")
    distances.sort(key=lambda item: (item[0], item[1]))
    if max_distance is not None and distances[0][0] > max_distance:
        return {}
    nearest = distances[:max_influences]
    exact = [(distance, name) for distance, name in nearest if distance <= 1e-12]
    if exact:
        equal = 1.0 / len(exact)
        return {name: equal for _, name in exact}
    raw = [(1.0 / (distance ** falloff_power), name) for distance, name in nearest]
    total = sum(weight for weight, _ in raw)
    return {name: weight / total for weight, name in raw}


def smooth_vertex_weights(
    weights_by_vertex: Sequence[Mapping[str, float]],
    adjacency: Sequence[Iterable[int]],
    *,
    iterations: int = 1,
    factor: float = 0.5,
    max_influences: int = 4,
) -> list[dict[str, float]]:
    """Smooth spatial weight noise across mesh edges without changing vertex count.

    Each pass blends a vertex with the mean weights of its immediate neighbours,
    then prunes to the strongest influences and renormalizes. This is a geometric
    regularizer only: it cannot infer anatomical boundaries or correct a wrong
    bone assignment. Disconnected vertices remain unchanged.
    """
    if len(weights_by_vertex) != len(adjacency):
        raise ValueError("weights and adjacency must have the same vertex count.")
    if not isinstance(iterations, int) or iterations < 0:
        raise ValueError("iterations must be a non-negative integer.")
    if not math.isfinite(factor) or not 0.0 <= factor <= 1.0:
        raise ValueError("factor must be finite and between zero and one.")
    if not isinstance(max_influences, int) or max_influences < 1:
        raise ValueError("max_influences must be a positive integer.")

    current: list[dict[str, float]] = []
    for index, row in enumerate(weights_by_vertex):
        cleaned = {str(name): float(value) for name, value in row.items()}
        if any(not math.isfinite(value) or value < 0 for value in cleaned.values()):
            raise ValueError(f"Vertex {index} has invalid weights.")
        total = sum(cleaned.values())
        if cleaned and abs(total - 1.0) > 1e-5:
            raise ValueError(f"Vertex {index} weights must sum to one.")
        current.append(cleaned)

    graph: list[tuple[int, ...]] = []
    for index, neighbours in enumerate(adjacency):
        values = tuple(sorted(set(int(n) for n in neighbours)))
        if any(n < 0 or n >= len(current) or n == index for n in values):
            raise ValueError(f"Vertex {index} has invalid adjacency.")
        graph.append(values)

    for _ in range(iterations):
        updated = []
        for index, row in enumerate(current):
            neighbours = [current[n] for n in graph[index] if current[n]]
            if not row or not neighbours or factor == 0:
                updated.append(dict(row))
                continue
            mean: dict[str, float] = {}
            for neighbour in neighbours:
                for name, value in neighbour.items():
                    mean[name] = mean.get(name, 0.0) + value / len(neighbours)
            names = set(row) | set(mean)
            blended = {
                name: (1.0 - factor) * row.get(name, 0.0) + factor * mean.get(name, 0.0)
                for name in names
            }
            strongest = sorted(blended.items(), key=lambda item: (-item[1], item[0]))[:max_influences]
            total = sum(value for _, value in strongest)
            updated.append({name: value / total for name, value in strongest} if total > 0 else {})
        current = updated
    return current
