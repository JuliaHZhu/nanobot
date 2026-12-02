"""Citation-graph metrics: authority, hubs, and co-citation fronts.

Everything here is deterministic graph arithmetic on a local adjacency map. No
model, no network, no randomness: the same graph always yields the same ranks,
so a reading can be reproduced next month and compared honestly.

Three questions the metrics answer:

* **who is seminal?** — PageRank on the citation graph (authority, not popularity);
* **who reviews the field?** — HITS hubs, which point at many authorities;
* **what is being read together?** — co-citation pairs, the local signal for a
  research front.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

DAMPING = 0.85
ITERATIONS = 50
TOLERANCE = 1e-10
CO_CITATION_MIN = 2


def _nodes(graph: dict[str, set[str]]) -> list[str]:
    return sorted(graph)


def pagerank(
    graph: dict[str, set[str]],
    *,
    damping: float = DAMPING,
    iterations: int = ITERATIONS,
    tolerance: float = TOLERANCE,
) -> dict[str, float]:
    """Authority by random walk over "cites" edges: cited work accumulates rank."""
    nodes = _nodes(graph)
    if not nodes:
        return {}
    total = len(nodes)
    rank = {node: 1.0 / total for node in nodes}
    for _ in range(iterations):
        incoming_sum = {node: 0.0 for node in nodes}
        for node in nodes:
            targets = graph[node]
            if not targets:
                continue
            share = rank[node] / len(targets)
            for target in targets:
                if target in incoming_sum:
                    incoming_sum[target] += share
        updated = {
            node: (1 - damping) / total + damping * incoming_sum[node] for node in nodes
        }
        delta = sum(abs(updated[node] - rank[node]) for node in nodes)
        rank = updated
        if delta < tolerance:
            break
    # Dangling nodes leak probability; renormalise so the output always sums to 1.
    total_rank = sum(rank.values()) or 1.0
    return {node: value / total_rank for node, value in rank.items()}


def hits(
    graph: dict[str, set[str]],
    *,
    iterations: int = ITERATIONS,
    tolerance: float = TOLERANCE,
) -> tuple[dict[str, float], dict[str, float]]:
    """(hubs, authorities): hubs cite many authorities; authorities are cited by hubs."""
    nodes = _nodes(graph)
    if not nodes:
        return {}, {}
    reverse: dict[str, set[str]] = {node: set() for node in nodes}
    for node in nodes:
        for target in graph[node]:
            reverse.setdefault(target, set()).add(node)

    hubs = {node: 1.0 for node in nodes}
    authorities = {node: 1.0 for node in nodes}
    for _ in range(iterations):
        new_authorities = {
            node: sum(hubs[citer] for citer in reverse.get(node, ())) for node in nodes
        }
        new_hubs = {node: sum(new_authorities.get(target, 0.0) for target in graph[node]) for node in nodes}
        norm_auth = sum(new_authorities.values()) or 1.0
        norm_hub = sum(new_hubs.values()) or 1.0
        new_authorities = {node: value / norm_auth for node, value in new_authorities.items()}
        new_hubs = {node: value / norm_hub for node, value in new_hubs.items()}
        delta = sum(abs(new_authorities[n] - authorities[n]) for n in nodes) + sum(
            abs(new_hubs[n] - hubs[n]) for n in nodes
        )
        authorities, hubs = new_authorities, new_hubs
        if delta < tolerance:
            break
    return hubs, authorities


def co_citation(graph: dict[str, set[str]], *, minimum: int = CO_CITATION_MIN) -> list[tuple[str, str, int]]:
    """Pairs cited by the same source, counted. The local signal for a research front."""
    counts: Counter[tuple[str, str]] = Counter()
    for node in _nodes(graph):
        cited = sorted(graph[node])
        for left, right in combinations(cited, 2):
            counts[(left, right)] += 1
    return [
        (left, right, count)
        for (left, right), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if count >= minimum
    ]


def couples(graph: dict[str, set[str]], *, minimum: int = CO_CITATION_MIN) -> list[dict[str, object]]:
    """Bibliographic coupling: sources that cite the same work, counted."""
    reverse: dict[str, set[str]] = {}
    for node in _nodes(graph):
        for target in graph[node]:
            reverse.setdefault(target, set()).add(node)
    counts: Counter[tuple[str, str]] = Counter()
    for citers in reverse.values():
        for left, right in combinations(sorted(citers), 2):
            counts[(left, right)] += 1
    return [
        {"left": left, "right": right, "shared": count}
        for (left, right), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if count >= minimum
    ]


def _undirected(graph: dict[str, set[str]]) -> dict[str, set[str]]:
    """Mirror the citation graph: community structure is not a directed notion."""
    mirrored: dict[str, set[str]] = {node: set() for node in graph}
    for node in graph:
        for target in graph[node]:
            mirrored.setdefault(target, set())
            mirrored[target].add(node)
            mirrored[node].add(target)
    return mirrored


def communities(graph: dict[str, set[str]], *, rounds: int = 20) -> dict[str, str]:
    """Deterministic label propagation.

    Each round is synchronous (labels read from the previous round) and ties break
    on the smallest label, so the result never depends on dictionary order.
    """
    mirror = _undirected(graph)
    labels = {node: node for node in sorted(mirror)}
    for _ in range(rounds):
        updated = dict(labels)
        changed = False
        for node in sorted(mirror):
            neighbours = mirror[node]
            if not neighbours:
                continue
            tallies: Counter[str] = Counter(labels[neighbour] for neighbour in neighbours)
            best = min(tallies.items(), key=lambda item: (-item[1], item[0]))[0]
            if best != labels[node]:
                updated[node] = best
                changed = True
        labels = updated
        if not changed:
            break
    return labels


def modularity(graph: dict[str, set[str]], labels: dict[str, str]) -> float:
    """Newman modularity of a partition, on the undirected projection."""
    mirror = _undirected(graph)
    total_edges = sum(len(neighbours) for neighbours in mirror.values()) / 2
    if total_edges == 0:
        return 0.0
    internal: Counter[str] = Counter()
    degree_sum: Counter[str] = Counter()
    for node, neighbours in mirror.items():
        community = labels.get(node, node)
        degree_sum[community] += len(neighbours)
        internal[community] += sum(
            1 for neighbour in neighbours if labels.get(neighbour, neighbour) == community
        )
    score = 0.0
    for community, degree in degree_sum.items():
        # internal counts both directions; halve it to compare with total_edges.
        score += (internal[community] / 2) / total_edges - (degree / (2 * total_edges)) ** 2
    return score


STRUCTURED_AT = 0.50
EMERGING_AT = 0.30


def structure(
    graph: dict[str, set[str]], *, rounds: int = 20, metadata: int = 0
) -> dict[str, object]:
    """Name how far the field is from having clear schools.

    Boundary cases are real. A field where everything cites everything else has no
    schools yet, and calling that "chaotic" is more honest than forcing a
    partition; the thresholds only name the state, they do not create one.

    `metadata` is the number of nodes carrying a source row. The rest exist only
    because some reference pointed at them, and a read of the field should say so
    rather than pretend the citation coverage is complete.
    """
    nodes = _nodes(graph)
    known = min(max(metadata, 0), len(nodes))
    if not nodes:
        return {
            "nodes": 0,
            "edges": 0,
            "communities": 0,
            "largest_share": 0.0,
            "modularity": 0.0,
            "state": "empty",
            "with_metadata": 0,
            "cited_only": 0,
        }
    labels = communities(graph, rounds=rounds)
    sizes = Counter(labels.values())
    score = modularity(graph, labels)
    if score >= STRUCTURED_AT:
        state = "structured"
    elif score >= EMERGING_AT:
        state = "emerging"
    else:
        state = "chaotic"
    return {
        "nodes": len(nodes),
        "edges": sum(len(graph[node]) for node in nodes),
        "communities": len(sizes),
        "largest_share": round(max(sizes.values()) / len(nodes), 3),
        "modularity": round(score, 3),
        "state": state,
        "with_metadata": known,
        "cited_only": len(nodes) - known,
    }


def ranks(graph: dict[str, set[str]], *, limit: int = 20) -> list[dict[str, object]]:
    """One table combining authority, hubness and in-degree for a quick read."""
    authority_rank = pagerank(graph)
    hubs, authorities = hits(graph)
    indegree = Counter()
    for node in graph:
        for target in graph[node]:
            indegree[target] += 1
    rows = [
        {
            "key": node,
            "pagerank": round(rank, 6),
            "authority": round(authorities.get(node, 0.0), 6),
            "hub": round(hubs.get(node, 0.0), 6),
            "cited_by": indegree.get(node, 0),
            "cites": len(graph[node]),
        }
        for node, rank in authority_rank.items()
    ]
    rows.sort(key=lambda row: (-row["pagerank"], -row["cited_by"], str(row["key"])))
    return rows[:limit]
