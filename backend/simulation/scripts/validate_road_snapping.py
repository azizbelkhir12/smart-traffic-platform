from pathlib import Path
from time import perf_counter

import sumolib


NETWORK_PATH = (
    Path(__file__).resolve().parents[1]
    / "scenarios/greater_tunis/osm.net.xml"
)

MAX_CANDIDATES = 5

LOCATIONS = {
    "Ariana": (36.8625, 10.1956),
    "Raoued": (36.9400, 10.1900),
    "La Marsa": (36.8780, 10.3240),
    "Tebourba": (36.8300, 9.8400),
}


def find_candidates(network, lat, lon):

    x, y = network.convertLonLat2XY(lon, lat)

    for radius in (50, 100):

        candidates = [
            (edge, distance)
            for edge, distance
            in network.getNeighboringEdges(
                x, y, radius
            )
            if edge.allows("passenger")
        ]

        if candidates:

            return sorted(
                candidates,
                key=lambda item: item[1]
            )[:MAX_CANDIDATES]

    return []


def validate_journey(
    network,
    departure,
    destination
):

    print(f"\n--- {departure} -> {destination} ---")

    departure_candidates = find_candidates(
        network, *LOCATIONS[departure]
    )

    destination_candidates = find_candidates(
        network, *LOCATIONS[destination]
    )

    print(
        f"Departure candidates: "
        f"{len(departure_candidates)}"
    )

    print(
        f"Destination candidates: "
        f"{len(destination_candidates)}"
    )

    pairs = sorted(
        [
            (start, end, start_dist, end_dist)
            for start, start_dist
            in departure_candidates
            for end, end_dist
            in destination_candidates
        ],
        key=lambda pair: pair[2] + pair[3]
    )

    started = perf_counter()

    for attempt, pair in enumerate(pairs, 1):

        start, end, start_dist, end_dist = pair

        path, cost = network.getShortestPath(
            start,
            end,
            vClass="passenger"
        )

        if path is None:

            print(
                f"Attempt {attempt}: NO ROUTE | "
                f"{start.getID()} -> {end.getID()}"
            )

            continue

        print(f"Attempt {attempt}: SUCCESS")

        print(f"Departure edge: {start.getID()}")
        print(f"Destination edge: {end.getID()}")

        print(
            f"Departure snapping: "
            f"{start_dist:.2f}m"
        )

        print(
            f"Destination snapping: "
            f"{end_dist:.2f}m"
        )

        print(f"Distance: {cost / 1000:.2f} km")
        print(f"Road segments: {len(path)}")

        print(
            f"Execution time: "
            f"{perf_counter() - started:.3f}s"
        )

        return True

    print("FAILED: No reachable candidate pair.")

    return False


def main():

    print("Loading Greater Tunis network...")

    network = sumolib.net.readNet(
        str(NETWORK_PATH)
    )

    journeys = [
        ("Ariana", "Raoued"),
        ("La Marsa", "Tebourba"),
    ]

    passed = sum(
        validate_journey(
            network, departure, destination
        )
        for departure, destination in journeys
    )

    print(
        f"\nFailed journey recovery: "
        f"{passed}/{len(journeys)}"
    )


if __name__ == "__main__":
    main()