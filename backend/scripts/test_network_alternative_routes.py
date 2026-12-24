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

from app.services.alternative_route_service import (
    alternative_route_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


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

    # Reuse the previously validated candidate pair.

    start_candidate = next(
        candidate
        for candidate in start["candidates"]
        if candidate["edge_id"] == "98604778#4"
    )

    end_candidate = next(
        candidate
        for candidate in end["candidates"]
        if candidate["edge_id"] == "1533927712"
    )

    print("PASS - Departure and destination snapped")

    print("\nGenerating alternative itineraries...")

    started_at = time.perf_counter()

    result = (
        alternative_route_service.generate_network_routes(
            start_candidate=start_candidate,
            end_candidate=end_candidate,
            snapshot=snapshot,
        )
    )

    elapsed = time.perf_counter() - started_at

    routes = result["routes"]

    assert routes

    adjacency = (
        routing_network_service.get_adjacency()
    )

    signatures = set()

    print("\nGENERATION SUMMARY")
    print("=" * 60)

    print("Scenario:", result["scenario"])

    print(
        "Simulation time:",
        result["simulation_time"],
    )

    print("Status:", result["status"])

    print(
        "Shortest distance:",
        round(
            result["shortest_distance_m"] / 1000,
            3,
        ),
        "km",
    )

    print(
        "Maximum permitted distance:",
        round(
            result["maximum_distance_m"] / 1000,
            3,
        ),
        "km",
    )

    print(
        "Accepted candidates:",
        result["candidate_count"],
    )

    print(
        "Selected routes:",
        result["route_count"],
    )

    for name, value in result["statistics"].items():

        print(f"{name}: {value}")

    for route in routes:

        traffic = route["traffic"]

        print("\n" + "=" * 60)

        print("ROUTE:", route["route_id"])

        print(
            "Generation method:",
            route["generation_method"],
        )

        print(
            "Excluded edge:",
            route["excluded_edge"],
        )

        print("Penalty:", route["penalty"])

        print(
            "Distance:",
            round(route["distance_m"] / 1000, 3),
            "km",
        )

        print(
            "Road segments:",
            len(route["edge_ids"]),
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
            "Coverage:",
            round(
                traffic["coverage_percentage"],
                2,
            ),
            "%",
        )

        print(
            "Additional distance:",
            round(
                (route["detour_ratio"] - 1) * 100,
                2,
            ),
            "%",
        )

        # Validate endpoints.

        assert route["edge_ids"][0] == (
            start_candidate["edge_id"]
        )

        assert route["edge_ids"][-1] == (
            end_candidate["edge_id"]
        )

        # Validate directed connections.

        for current, target in zip(
            route["edge_ids"][:-1],
            route["edge_ids"][1:],
        ):

            assert target in adjacency[current]

        # Validate route uniqueness.

        signature = tuple(route["edge_ids"])

        assert signature not in signatures

        signatures.add(signature)

        # Validate detour constraint.

        assert route["distance_m"] <= (
            result["maximum_distance_m"] + 1e-6
        )

        # Validate distance calculation.

        assert math.isclose(
            route["distance_m"],
            sum(
                segment["travelled_length_m"]
                for segment in route["segments"]
            ),
        )

        # Validate excluded road.

        if route["excluded_edge"] is not None:

            assert route["excluded_edge"] not in (
                route["edge_ids"]
            )

        # Validate congestion.

        assert (
            0 <= traffic["congestion_score"] <= 1
        )

        assert math.isclose(
            traffic["coverage_percentage"],
            100.0,
        )

        assert traffic[
            "eligible_for_recommendation"
        ]

        print("PASS - Route validation")

    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)

    print("Distinct itineraries:", len(signatures))

    print(
        "Total execution time:",
        round(elapsed, 3),
        "seconds",
    )

    if len(routes) > 1:

        print(
            "PASS - Multiple real-network "
            "alternatives generated"
        )

    else:

        print(
            "INCONCLUSIVE - Only one feasible "
            "itinerary discovered"
        )

    print(
        "\nALL NETWORK ALTERNATIVE "
        "ROUTE INTEGRITY TESTS PASSED"
    )


if __name__ == "__main__":
    main()