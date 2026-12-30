from pathlib import Path
from time import perf_counter
from collections import deque

import sumolib


NETWORK_PATH = (
    Path(__file__).resolve().parents[1]
    / "scenarios/greater_tunis/osm.net.xml"
)

TEST_LOCATIONS = {
    "Tunis Centre": (36.8065, 10.1815),
    "Ariana": (36.8625, 10.1956),
    "Manouba": (36.8080, 10.0970),
    "Ben Arous": (36.7530, 10.2180),
    "La Marsa": (36.8780, 10.3240),
    "Raoued": (36.9400, 10.1900),
    "Mornag": (36.6800, 10.2900),
    "Tebourba": (36.8300, 9.8400),
    "Hammam Lif": (36.7300, 10.3400),
}


def find_nearest_edge(network, lat, lon):

    x, y = network.convertLonLat2XY(lon, lat)

    for radius in (50, 100, 200, 500):

        candidates = [
            (edge, distance)
            for edge, distance
            in network.getNeighboringEdges(
                x, y, radius
            )
            if edge.allows("passenger")
        ]

        if candidates:
            return min(
                candidates,
                key=lambda item: item[1]
            )

    return None, None


def get_reachable_edges(start_edge):

    visited = {start_edge}
    queue = deque([start_edge])

    while queue:

        current = queue.popleft()

        for target, connections in (
            current.getOutgoing().items()
        ):

            if target in visited:
                continue

            if not target.allows("passenger"):
                continue

            allowed = any(
                connection.getFromLane().allows("passenger")
                and connection.getToLane().allows("passenger")
                for connection in connections
            )

            if not allowed:
                continue

            visited.add(target)
            queue.append(target)

    return visited


def main():

    print("Loading Greater Tunis network...")

    started = perf_counter()

    network = sumolib.net.readNet(
        str(NETWORK_PATH)
    )

    print(
        f"Network loading time: "
        f"{perf_counter() - started:.2f}s"
    )

    edges = [
        edge for edge in network.getEdges()
        if edge.allows("passenger")
    ]

    print(f"Passenger edges: {len(edges):,}")

    locations = {}

    print("\n--- GPS LOCATION VALIDATION ---")

    for name, (lat, lon) in TEST_LOCATIONS.items():

        edge, distance = find_nearest_edge(
            network, lat, lon
        )

        if edge is None:

            print(f"{name}: NO ROAD FOUND")
            continue

        locations[name] = edge

        print(
            f"{name}: OK | "
            f"Edge: {edge.getID()} | "
            f"Distance: {distance:.2f}m"
        )

    print("\n--- NETWORK REACHABILITY ---")

    for name, edge in locations.items():

        started = perf_counter()

        reachable = get_reachable_edges(edge)

        percentage = (
            len(reachable) / len(edges) * 100
        )

        print(
            f"{name}: "
            f"{len(reachable):,} reachable edges | "
            f"{percentage:.2f}% | "
            f"{perf_counter() - started:.2f}s"
        )

    print("\n--- ROUTE VALIDATION ---")

    journeys = [
        ("Tunis Centre", "Ariana"),
        ("Tunis Centre", "La Marsa"),
        ("Manouba", "Ben Arous"),
        ("Ariana", "Raoued"),
        ("Mornag", "Tunis Centre"),
        ("Tebourba", "La Marsa"),
        ("Hammam Lif", "Manouba"),
        ("La Marsa", "Hammam Lif"),
        ("La Marsa", "Tebourba"),
    ]

    passed = 0

    for departure, destination in journeys:

        if (
            departure not in locations
            or destination not in locations
        ):

            print(
                f"{departure} -> {destination}: "
                "LOCATION UNAVAILABLE"
            )

            continue

        started = perf_counter()

        path, cost = network.getShortestPath(
            locations[departure],
            locations[destination],
            vClass="passenger"
        )

        elapsed = perf_counter() - started

        if path is None:

            print(
                f"{departure} -> {destination}: "
                "NO ROUTE"
            )

            continue

        passed += 1

        print(
            f"{departure} -> {destination}: "
            f"OK | {cost / 1000:.2f} km | "
            f"{len(path)} edges | "
            f"{elapsed:.3f}s"
        )

    print(
        f"\nRoute tests passed: "
        f"{passed}/{len(journeys)}"
    )


if __name__ == "__main__":
    main()