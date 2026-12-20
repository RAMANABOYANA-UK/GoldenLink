# backend/routing.py
import heapq
from mock_data import HOSPITALS, AMBULANCES, ROAD_GRAPH, NODE_COORDS

def dijkstra(graph, start, end):
    pq = [(0, start, [start])]
    seen = set()
    while pq:
        dist, node, path = heapq.heappop(pq)
        if node in seen: continue
        seen.add(node)
        if node == end:
            return dist, path
        for neighbor, weight in graph.get(node, {}).items():
            if neighbor not in seen:
                heapq.heappush(pq, (dist + weight, neighbor, path + [neighbor]))
    return float("inf"), []

def path_to_coords(path):
    return [NODE_COORDS[n] for n in path if n in NODE_COORDS]

def select_ambulance():
    best = None
    best_dist = float("inf")
    for aid, info in AMBULANCES.items():
        if not info["available"]: continue
        node = f"{aid}_pos"
        if node not in ROAD_GRAPH:
            node = "junction_1"
        dist, path = dijkstra(ROAD_GRAPH, "crash_site", node)
        if dist < best_dist:
            best_dist = dist
            best = (aid, info, dist, list(reversed(path)))
    return best

def select_hospital(required_specialist="general"):
    candidates = []
    for hid, h in HOSPITALS.items():
        if h["beds"] <= 0: continue
        if required_specialist not in h["specialists"]: continue
        dist, path = dijkstra(ROAD_GRAPH, "crash_site", hid)
        score = dist - (h["trauma_level"] * 1.5) - (h["beds"] * 0.2)
        candidates.append((score, hid, h, dist, path))
    candidates.sort(key=lambda x: x[0])
    return candidates[0] if candidates else None