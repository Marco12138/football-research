"""Exact full-eligible and two-hop bridge scopes on the same undirected graph."""
from __future__ import annotations

import networkx as nx

VERSION = "bridge-scope-v1"


def edge_id(a: str, b: str) -> str:
    """Return a stable identifier for an undirected identity pair."""
    return "|".join(sorted((a, b)))


def compare_scopes(graph: nx.Graph, root: str, maximum_hops: int = 2) -> dict:
    """Keep complete eligible topology separate from a display-induced bottleneck."""
    if root not in graph or graph.is_directed() or graph.is_multigraph():
        raise ValueError("An undirected simple graph with the selected root is required")
    ordered = nx.Graph()
    ordered.add_nodes_from(sorted(graph.nodes))
    ordered.add_edges_from(sorted(tuple(sorted(e)) for e in graph.edges))
    graph = ordered
    depth = dict(nx.single_source_shortest_path_length(graph, root, cutoff=maximum_hops))
    local = graph.subgraph(depth)
    full_bridges = sorted(edge_id(a, b) for a, b in nx.bridges(graph))
    local_bridges = sorted(edge_id(a, b) for a, b in nx.bridges(local))
    local_edges = sorted(edge_id(a, b) for a, b in local.edges)
    displayed_full = sorted(set(full_bridges) & set(local_edges))
    if not set(displayed_full) <= set(local_bridges):
        raise ArithmeticError("A full bridge must remain a bridge in the induced local graph")
    local_only = sorted(set(local_bridges)-set(full_bridges))
    routes = []
    for key in local_only:
        a, b = key.split("|")
        reduced = graph.copy()
        reduced.remove_edge(a, b)
        route = nx.shortest_path(reduced, a, b)
        routes.append({"edge_id": key, "node_ids": route,
                       "outside_local_ids": sorted(set(route)-set(depth)),
                       "is_feasible_pass_sequence": False})
    return {"version": VERSION, "primary_scope": "full_eligible_teammates",
            "full_node_ids": sorted(graph.nodes), "local_node_ids": sorted(depth),
            "full_edge_ids": sorted(edge_id(a, b) for a, b in graph.edges),
            "local_edge_ids": local_edges, "full_bridge_ids": full_bridges,
            "local_bridge_ids": local_bridges, "displayed_full_bridge_ids": displayed_full,
            "local_only_bridge_ids": local_only, "outside_local_bridge_ids": sorted(set(full_bridges)-set(local_edges)),
            "full_component_count": nx.number_connected_components(graph),
            "local_component_count": nx.number_connected_components(local),
            "bypass_routes": routes, "maximum_hops": maximum_hops,
            "is_complete_team_truth": False}
