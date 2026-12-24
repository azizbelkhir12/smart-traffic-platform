import math
import time

from uuid import UUID

from app.core.database import SessionLocal

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.journey_planning_service import (
    journey_planning_service,
)

from app.services.routing_network_service import (
    routing_network_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


LOCATIONS = {
    "central_departure": (36.8002, 10.1610),
    "central_destination": (36.8188, 10.1658),
    "bardo": (36.8090, 10.1340),
    "tunis_centre": (36.8000, 10.1800),
    "el_menzah": (36.8450, 10.1650),
    "lafayette": (36.8150, 10.1800),
    "outside": (36.9500, 10.3500),
}


TEST_CASES = [
    (
        "Central Tunis reference",
        "central_departure",
        "central_destination",
        None,
    ),
    (
        "Bardo to Tunis Centre",
        "bardo",
        "tunis_centre",
        None,
    ),
    (
        "Tunis Centre to El Menzah",
        "tunis_centre",
        "el_menzah",
        None,
    ),
    (
        "El Menzah to Lafayette",
        "el_menzah",
        "lafayette",
        None,
    ),
    (
        "Lafayette to Bardo",
        "lafayette",
        "bardo",
        None,
    ),
    (
        "Tunis Centre to Bardo",
        "tunis_centre",
        "bardo",
        None,
    ),
    (
        "Outside departure",
        "outside",
        "tunis_centre",
        "departure_unavailable",
    ),
    (
        "Outside destination",
        "tunis_centre",
        "outside",
        "destination_unavailable",
    ),
    (
        "Identical locations",
        "tunis_centre",
        "tunis_centre",
        "same_location",
    ),
]


def validate_routes(result, adjacency):

    routes = result["routes"]

    assert routes

    assert result["ranking_criterion"] == "congestion"

    assert result["data_origin"] == "simulated"

    signatures = set()

    start_edge = result[
        "selected_departure"
    ]["edge_id"]

    end_edge = result[
        "selected_destination"
    ]["edge_id"]

    for route in routes:

        signature = tuple(route["edge_ids"])

        assert signature not in signatures

        signatures.add(signature)

        assert signature[0] == start_edge

        assert signature[-1] == end_edge

        for current, target in zip(
            signature[:-1],
            signature[1:],
        ):

            assert target in adjacency[current]

        assert route["distance_m"] <= (
            result["maximum_distance_m"] + 1e-6
        )

        traffic = route["traffic"]

        assert math.isclose(
            traffic["coverage_percentage"],
            100.0,
        )

        assert (
            0 <= traffic["congestion_score"] <= 1
        )

    eligible = [
        route
        for route in routes
        if route["traffic"][
            "eligible_for_recommendation"
        ]
    ]

    scores = [
        route["traffic"]["congestion_score"]
        for route in eligible
    ]

    assert scores == sorted(scores)

    recommended = [
        route
        for route in routes
        if route["recommended"]
    ]

    if result["recommendation_status"] in (
        "confirmed",
        "confirmed_tie",
    ):

        assert len(recommended) == 1

        winner = recommended[0]

        assert winner["id"] == (
            result["recommended_route_id"]
        )

        assert winner["traffic"][
            "congestion_score"
        ] == min(scores)

        if result["recommendation_status"] == (
            "confirmed_tie"
        ):

            tied = [
                route
                for route in eligible

                if route["traffic"]["congestion_score"]
                == min(scores)
            ]

            assert winner["distance_m"] == min(
                route["distance_m"]
                for route in tied
            )

    else:

        assert not recommended

        assert result["recommended_route_id"] is None


def main():

    print("Loading routing network...")

    started_at = time.perf_counter()

    adjacency = (
        routing_network_service.get_adjacency()
    )

    network_time = (
        time.perf_counter() - started_at
    )

    print(
        "Network initialization:",
        round(network_time, 3),
        "seconds",
    )

    print("\nLoading congestion snapshot...")

    started_at = time.perf_counter()

    with SessionLocal() as db:

        snapshot = (
            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=SIMULATION_TIME,
            )
        )

    snapshot_time = (
        time.perf_counter() - started_at
    )

    print(
        "Snapshot loading:",
        round(snapshot_time, 3),
        "seconds",
    )

    print(
        "Traffic coverage:",
        snapshot["coverage_percentage"],
        "%",
    )

    passed = 0
    failed = 0

    valid_journeys = 0
    multiple_routes = 0
    confirmed = 0

    execution_times = []

    for name, start_key, end_key, expected in TEST_CASES:

        print("\n" + "=" * 60)
        print("TEST:", name)
        print("=" * 60)

        start_lat, start_lng = LOCATIONS[start_key]

        end_lat, end_lng = LOCATIONS[end_key]

        try:

            result = (
                journey_planning_service
                .plan_with_snapshot(
                    start_lat=start_lat,

                    start_lng=start_lng,

                    end_lat=end_lat,

                    end_lng=end_lng,

                    snapshot=snapshot,
                )
            )

            status = result["recommendation_status"]

            print("Status:", status)

            print(
                "Route count:",
                result["route_count"],
            )

            if expected is not None:

                assert status == expected

                assert result["routes"] == []

                passed += 1

                print("PASS - Expected unavailable status")

                continue

            validate_routes(
                result=result,
                adjacency=adjacency,
            )

            valid_journeys += 1

            if result["route_count"] > 1:

                multiple_routes += 1

            if status in (
                "confirmed",
                "confirmed_tie",
            ):

                confirmed += 1

            print(
                "Departure edge:",
                result["selected_departure"]["edge_id"],
            )

            print(
                "Destination edge:",
                result["selected_destination"]["edge_id"],
            )

            print(
                "Departure snapping:",
                result["departure"]["snapping_method"],
            )

            print(
                "Destination snapping:",
                result["destination"]["snapping_method"],
            )

            print(
                "Candidate pair attempts:",
                result["candidate_pair_attempts"],
            )

            print(
                "Recommended route:",
                result["recommended_route_id"],
            )

            print(
                "Preferred route:",
                result["preferred_route_id"],
            )

            for route in result["routes"]:

                print(
                    f"Route {route['id']} | "
                    f"Rank {route['rank']} | "
                    f"{route['distance']:.3f} km | "
                    f"Congestion "
                    f"{route['traffic']['congestion_score'] * 100:.6f}%"
                )

            print("\nPERFORMANCE")

            for stage, milliseconds in (
                result["timings_ms"].items()
            ):

                print(
                    f"{stage}: "
                    f"{milliseconds:.2f} ms"
                )

            execution_times.append(
                result["timings_ms"][
                    "planning_total_ms"
                ]
            )

            passed += 1

            print("\nPASS - Journey validated")

        except Exception as error:

            failed += 1

            print(
                f"FAIL - {type(error).__name__}: "
                f"{error}"
            )

    print("\n" + "=" * 60)
    print("FINAL VALIDATION SUMMARY")
    print("=" * 60)

    print("Total test cases:", len(TEST_CASES))

    print("Passed:", passed)

    print("Failed:", failed)

    print("Valid journeys:", valid_journeys)

    print(
        "Journeys with multiple routes:",
        multiple_routes,
    )

    print(
        "Confirmed recommendations:",
        confirmed,
    )

    print(
        "Network initialization:",
        round(network_time, 3),
        "seconds",
    )

    print(
        "Snapshot loading:",
        round(snapshot_time, 3),
        "seconds",
    )

    if execution_times:

        print(
            "Average warm planning time:",
            round(
                sum(execution_times)
                / len(execution_times),
                2,
            ),
            "ms",
        )

        print(
            "Maximum warm planning time:",
            round(max(execution_times), 2),
            "ms",
        )

    assert failed == 0, (
        f"{failed} journey tests failed"
    )

    print("\nALL MULTIPLE JOURNEY TESTS PASSED")


if __name__ == "__main__":
    main()