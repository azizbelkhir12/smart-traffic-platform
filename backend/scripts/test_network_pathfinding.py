import math
import time

from uuid import UUID

from app.core.database import SessionLocal

from app.services.road_snapping_service import (
    road_snapping_service,
)

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.pathfinding_service import (
    pathfinding_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0

PENALTIES = [0, 5, 15]


def evaluate_path(path, snapshot):

    matched_segments = []

    for segment in path["segments"]:

        edge_id = segment["edge_id"]

        length = segment["travelled_length_m"]

        if length <= 0:
            continue

        observation = snapshot[
            "traffic_by_edge"
        ].get(edge_id)

        if observation is None:
            continue

        matched_segments.append({
            "matched_length_m": length,

            "congestion_index":
                observation["congestion_index"],
        })

    return route_congestion_service.calculate({
        "route_id": 0,

        "route_length_m": path["distance_m"],

        "matched_segments": matched_segments,
    })


def main():

    print("Loading congestion snapshot...")

    with SessionLocal() as db:

        snapshot = (
            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=SIMULATION_TIME,
            )
        )

    print("PASS - Snapshot loaded")

    start = road_snapping_service.snap_adaptive(
        latitude=36.8002,
        longitude=10.1610,
    )

    end = road_snapping_service.snap_adaptive(
        latitude=36.8188,
        longitude=10.1658,
    )

    assert start["candidates"]
    assert end["candidates"]

    print("PASS - Departure and destination snapped")

    adjacency = (
        routing_network_service.get_adjacency()
    )

    # Select the nearest reachable candidate pair.
    # Keep the same pair for all penalty tests.

    selected_pair = None
    baseline = None

    candidate_pairs = sorted(
        [
            (start_candidate, end_candidate)

            for start_candidate
            in start["candidates"]

            for end_candidate
            in end["candidates"]
        ],

        key=lambda pair: (
            pair[0]["distance_m"]
            + pair[1]["distance_m"]
        ),
    )

    for start_candidate, end_candidate in candidate_pairs:

        path = pathfinding_service.find_network_path(
            start_candidate=start_candidate,
            end_candidate=end_candidate,
            snapshot=snapshot,
            penalty=0,
        )

        if path is not None and path["distance_m"] > 0:

            selected_pair = (
                start_candidate,
                end_candidate,
            )

            baseline = path
            break

    assert selected_pair is not None, (
        "No reachable candidate pair"
    )

    start_candidate, end_candidate = selected_pair

    print("\nSelected departure:",
          start_candidate["edge_id"])

    print("Selected destination:",
          end_candidate["edge_id"])

    print("PASS - Reachable candidate pair")

    results = []

    for penalty in PENALTIES:

        print("\n" + "=" * 60)
        print("CONGESTION PENALTY:", penalty)

        started_at = time.perf_counter()

        path = pathfinding_service.find_network_path(
            start_candidate=start_candidate,
            end_candidate=end_candidate,
            snapshot=snapshot,
            penalty=penalty,
        )

        elapsed = time.perf_counter() - started_at

        assert path is not None
        assert path["distance_m"] > 0

        assert path["edge_ids"][0] == (
            start_candidate["edge_id"]
        )

        assert path["edge_ids"][-1] == (
            end_candidate["edge_id"]
        )

        # Verify every directed connection

        for current, target in zip(
            path["edge_ids"][:-1],
            path["edge_ids"][1:],
        ):

            assert target in adjacency[current], (
                f"Invalid connection: "
                f"{current} -> {target}"
            )

        # Verify total travelled length

        assert math.isclose(
            path["distance_m"],

            sum(
                segment["travelled_length_m"]
                for segment in path["segments"]
            ),
        )

        traffic = evaluate_path(
            path,
            snapshot,
        )

        assert traffic["congestion_score"] is not None

        assert math.isclose(
            traffic["coverage_percentage"],
            100.0,
        )

        assert (
            path["distance_m"]
            >= baseline["distance_m"] - 1e-6
        )

        print(
            "Distance:",
            round(path["distance_m"] / 1000, 3),
            "km",
        )

        print(
            "Road segments:",
            len(path["edge_ids"]),
        )

        print(
            "Congestion:",
            round(
                traffic["congestion_score"] * 100,
                4,
            ),
            "%",
        )

        print(
            "Congestion level:",
            traffic["congestion_level"],
        )

        print(
            "Coverage:",
            traffic["coverage_percentage"],
            "%",
        )

        print(
            "Generation cost:",
            round(path["path_cost"], 2),
        )

        print(
            "Visited edges:",
            path.get("visited_edges", 0),
        )

        print(
            "Execution time:",
            round(elapsed, 3),
            "seconds",
        )

        results.append({
            "penalty": penalty,
            "path": path,
            "traffic": traffic,
        })

        print("PASS - Directed path validation")

    unique_paths = {
        tuple(result["path"]["edge_ids"])
        for result in results
    }

    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)

    print("Evaluated paths:", len(results))
    print("Distinct paths:", len(unique_paths))

    print(
        "\nALL NETWORK PATHFINDING TESTS PASSED"
    )


if __name__ == "__main__":
    main()