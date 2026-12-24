import math

from uuid import UUID

from app.core.database import SessionLocal

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.journey_planning_service import (
    journey_planning_service,
)

from app.services.route_geometry_service import (
    route_geometry_service,
)

from app.services.travel_duration_service import (
    travel_duration_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


def main():

    print("Loading congestion snapshot...")

    with SessionLocal() as db:

        snapshot = (
            congestion_snapshot_service
            .load_snapshot(
                db=db,

                run_id=RUN_ID,

                simulation_time=SIMULATION_TIME,
            )
        )

    print("PASS - Snapshot loaded")

    result = (
        journey_planning_service
        .plan_with_snapshot(
            start_lat=36.8002,
            start_lng=10.1610,

            end_lat=36.8188,
            end_lng=10.1658,

            snapshot=snapshot,
        )
    )

    assert result["routes"]

    print("PASS - Journey planned")

    original_recommendation = result[
        "recommended_route_id"
    ]

    original_ranking = [
        (
            route["id"],
            route["rank"],
            route["recommended"],
            route["traffic"]["congestion_score"],
        )

        for route in result["routes"]
    ]

    result = (
        route_geometry_service
        .enrich_recommendation(result)
    )

    print("PASS - Route geometry generated")

    result = (
        travel_duration_service
        .enrich_recommendation(
            result=result,

            snapshot=snapshot,
        )
    )

    print("PASS - Travel duration estimated")

    for route in result["routes"]:

        print("\n" + "=" * 60)

        print("ROUTE:", route["id"])

        print("Rank:", route["rank"])

        print(
            "Recommended:",
            route["recommended"],
        )

        print(
            "Distance:",
            round(route["distance"], 3),
            "km",
        )

        print(
            "Congestion:",
            round(
                route["traffic"][
                    "congestion_score"
                ] * 100,
                6,
            ),
            "%",
        )

        print(
            "Estimated duration:",
            round(route["duration"], 2),
            "minutes",
        )

        print(
            "Free-flow duration:",
            round(
                route[
                    "free_flow_duration_seconds"
                ] / 60,
                2,
            ),
            "minutes",
        )

        print(
            "Estimated delay:",
            round(
                route[
                    "estimated_delay_seconds"
                ],
                2,
            ),
            "seconds",
        )

        print(
            "Estimated average speed:",
            round(
                route[
                    "estimated_average_speed_kmh"
                ],
                2,
            ),
            "km/h",
        )

        print(
            "Observed speed coverage:",
            round(
                route[
                    "observed_speed_coverage_percentage"
                ],
                2,
            ),
            "%",
        )

        print(
            "Empty road coverage:",
            round(
                route["empty_road_percentage"],
                2,
            ),
            "%",
        )

        print(
            "Fallback speed coverage:",
            round(
                route["fallback_speed_percentage"],
                2,
            ),
            "%",
        )

        print(
            "Minimum speed coverage:",
            round(
                route["minimum_speed_percentage"],
                2,
            ),
            "%",
        )

        # Validate duration.

        assert math.isfinite(
            route["duration_seconds"]
        )

        assert route["duration_seconds"] > 0

        assert math.isclose(
            route["duration"] * 60,
            route["duration_seconds"],
        )

        assert (
            route["duration_seconds"] + 1e-6
            >= route["free_flow_duration_seconds"]
        )

        assert (
            route["estimated_delay_seconds"] >= 0
        )

        # Validate speed source distribution.

        total_coverage = (
            route[
                "observed_speed_coverage_percentage"
            ]
            + route["empty_road_percentage"]
            + route["fallback_speed_percentage"]
        )

        assert math.isclose(
            total_coverage,
            100.0,
        )

        # Validate segment duration aggregation.

        assert math.isclose(
            sum(
                segment["duration_seconds"]

                for segment in route[
                    "segment_duration_estimates"
                ]
            ),

            route["duration_seconds"],
        )

        assert route["duration_is_estimated"]

        assert len(route["coordinates"]) >= 2

        print("PASS - Duration validation")

    # Verify recommendation has not changed.

    assert result["recommended_route_id"] == (
        original_recommendation
    )

    final_ranking = [
        (
            route["id"],
            route["rank"],
            route["recommended"],
            route["traffic"]["congestion_score"],
        )

        for route in result["routes"]
    ]

    assert final_ranking == original_ranking

    print("\nPASS - Original ranking preserved")

    print("PASS - Recommendation unchanged")

    print(
        "PASS - Travel duration is informational only"
    )

    print(
        "\nALL NETWORK TRAVEL DURATION TESTS PASSED"
    )


if __name__ == "__main__":
    main()