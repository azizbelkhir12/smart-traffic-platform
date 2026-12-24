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

from app.services.alternative_route_service import (
    alternative_route_service,
)

from app.services.route_recommendation_service import (
    route_recommendation_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


def main():

    started_at = time.perf_counter()

    print("Loading congestion snapshot...")

    with SessionLocal() as db:

        snapshot = (
            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=SIMULATION_TIME,
            )
        )

    print("PASS - Congestion snapshot loaded")

    start = road_snapping_service.snap_adaptive(
        latitude=36.8002,
        longitude=10.1610,
    )

    end = road_snapping_service.snap_adaptive(
        latitude=36.8188,
        longitude=10.1658,
    )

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

    print("\nGenerating alternative routes...")

    generation_result = (
        alternative_route_service.generate_network_routes(
            start_candidate=start_candidate,
            end_candidate=end_candidate,
            snapshot=snapshot,
        )
    )

    assert generation_result["route_count"] > 1

    print("PASS - Multiple alternatives generated")

    print("\nRanking routes by congestion...")

    result = (
        route_recommendation_service
        .recommend_network_routes(
            generation_result
        )
    )

    elapsed = time.perf_counter() - started_at

    print("\nRECOMMENDATION SUMMARY")
    print("=" * 60)

    print(
        "Routing engine:",
        result["routing_engine"],
    )

    print(
        "Scenario:",
        result["scenario"],
    )

    print(
        "Ranking criterion:",
        result["ranking_criterion"],
    )

    print(
        "Tie breaker:",
        result["tie_breaker"],
    )

    print(
        "Route count:",
        result["route_count"],
    )

    print(
        "Eligible routes:",
        result["eligible_route_count"],
    )

    print(
        "Recommendation status:",
        result["recommendation_status"],
    )

    print(
        "Recommended route:",
        result["recommended_route_id"],
    )

    print(
        "Preferred route:",
        result["preferred_route_id"],
    )

    print(
        "Equally congested routes:",
        result["equally_congested_route_ids"],
    )

    print(
        "Reason:",
        result["recommendation_reason"],
    )

    print("\nRANKED ITINERARIES")
    print("=" * 60)

    for route in result["routes"]:

        traffic = route["traffic"]

        print(
            f"\nRank {route['rank']} "
            f"- Route {route['id']}"
        )

        print(
            "Distance:",
            round(route["distance"], 3),
            "km",
        )

        print(
            "Congestion:",
            f"{traffic['congestion_score'] * 100:.8f}%",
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
            "Recommended:",
            route["recommended"],
        )

    # Validate ranking criterion.

    assert result["ranking_criterion"] == (
        "congestion"
    )

    print("\nPASS - Congestion ranking criterion")

    eligible = [
        route
        for route in result["routes"]
        if route["traffic"][
            "eligible_for_recommendation"
        ]
    ]

    scores = [
        route["traffic"]["congestion_score"]
        for route in eligible
    ]

    assert scores == sorted(scores)

    print("PASS - Correct congestion ordering")

    # Validate complete traffic coverage.

    for route in eligible:

        assert math.isclose(
            route["traffic"]["coverage_percentage"],
            100.0,
        )

    print("PASS - Complete traffic coverage")

    # Validate selected itinerary.

    recommended = [
        route
        for route in result["routes"]
        if route["recommended"]
    ]

    assert len(recommended) == 1

    winner = recommended[0]

    assert winner["id"] == (
        result["recommended_route_id"]
    )

    assert winner["traffic"][
        "congestion_score"
    ] == min(scores)

    print("PASS - Minimum congestion selected")

    # Validate distance tie-breaker.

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

    print("PASS - Distance tie-breaker")

    # Validate detour constraint.

    for route in eligible:

        assert route["distance_m"] <= (
            result["maximum_distance_m"] + 1e-6
        )

    print("PASS - Maximum detour respected")

    # Validate data provenance.

    assert result["data_origin"] == "simulated"

    assert result["acquisition_method"] == "traci"

    assert result["routing_engine"] == "sumo"

    print("PASS - Traffic provenance preserved")

    print("\nFINAL RECOMMENDATION")
    print("=" * 60)

    print("Recommended route:", winner["id"])

    print(
        "Distance:",
        round(winner["distance"], 3),
        "km",
    )

    print(
        "Congestion:",
        f"{winner['traffic']['congestion_score'] * 100:.8f}%",
    )

    print(
        "Total execution time:",
        round(elapsed, 3),
        "seconds",
    )

    print(
        "\nALL TUNIS RECOMMENDATION TESTS PASSED"
    )


if __name__ == "__main__":
    main()