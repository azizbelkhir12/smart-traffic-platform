import asyncio
import math

from uuid import UUID

from app.core.database import SessionLocal

from app.services.routing_service import (
    routing_service,
)

from app.services.route_recommendation_service import (
    route_recommendation_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


TEST_CASES = [
    {
        "name": "Central Tunis",
        "start": (36.8002, 10.1610),
        "end": (36.8188, 10.1658),
    },
    {
        "name": "Bab Saadoun - Lafayette",
        "start": (36.8100, 10.1570),
        "end": (36.8150, 10.1800),
    },
    {
        "name": "Bardo - Tunis Centre",
        "start": (36.8090, 10.1340),
        "end": (36.8000, 10.1800),
    },
    {
        "name": "El Menzah - Tunis Centre",
        "start": (36.8450, 10.1650),
        "end": (36.8000, 10.1800),
    },
    {
        "name": "Western - Eastern Tunis",
        "start": (36.8200, 10.1350),
        "end": (36.8250, 10.1950),
    },
    {
        "name": "Northern - Southern Tunis",
        "start": (36.8500, 10.1550),
        "end": (36.7900, 10.1750),
    },
]


async def main():

    multiple_route_cases = 0
    comparable_cases = 0
    confirmed_cases = 0
    uncertain_cases = 0

    for case in TEST_CASES:

        print("\n" + "=" * 65)
        print("CASE:", case["name"])

        start_lat, start_lng = case["start"]
        end_lat, end_lng = case["end"]

        routes = await routing_service.get_routes(
            start_lat=start_lat,
            start_lng=start_lng,
            end_lat=end_lat,
            end_lng=end_lng,
        )

        print("OSRM routes:", len(routes))

        if len(routes) < 2:

            print("SKIP - No alternative itinerary")
            continue

        multiple_route_cases += 1

        with SessionLocal() as db:

            result = (
                route_recommendation_service
                .recommend_simulation_routes(
                    db=db,
                    routes=routes,
                    run_id=RUN_ID,
                    simulation_time=SIMULATION_TIME,
                )
            )

        print(
            "Status:",
            result["recommendation_status"],
        )

        print(
            "Preferred route:",
            result["preferred_route_id"],
        )

        print(
            "Recommended route:",
            result["recommended_route_id"],
        )

        print(
            "Eligible routes:",
            result["eligible_route_count"],
        )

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

        assert (
            result["ranking_criterion"]
            == "congestion"
        )

        assert result["route_count"] == len(routes)

        if len(eligible) >= 2:
            comparable_cases += 1

        if eligible:

            assert (
                result["preferred_route_id"]
                == eligible[0]["id"]
            )

        for route in result["routes"]:

            traffic = route["traffic"]

            score = traffic["congestion_score"]

            print("\nRoute:", route["id"])
            print("Rank:", route["rank"])
            print("Distance:", route["distance"], "km")
            print("Duration:", route["duration"], "min")

            print(
                "Congestion:",
                f"{score * 100:.2f}%"
                if score is not None
                else "Unavailable",
            )

            print(
                "Coverage:",
                f"{traffic['coverage_percentage']:.2f}%",
            )

            print(
                "Congestion bounds:",
                f"{traffic['congestion_lower_bound'] * 100:.2f}%",
                "-",
                f"{traffic['congestion_upper_bound'] * 100:.2f}%",
            )

            print(
                "Recommended:",
                route["recommended"],
            )

            assert (
                0 <= traffic["coverage_percentage"] <= 100
            )

            if score is not None:

                assert (
                    traffic["congestion_lower_bound"] - 1e-9
                    <= score
                    <= traffic["congestion_upper_bound"] + 1e-9
                )

        status = result["recommendation_status"]

        if status == "confirmed":

            confirmed_cases += 1

            best = eligible[0]

            assert (
                result["recommended_route_id"]
                == best["id"]
            )

            for competitor in result["routes"]:

                if competitor["id"] == best["id"]:
                    continue

                assert (
                    best["traffic"]["congestion_upper_bound"]
                    <
                    competitor["traffic"]["congestion_lower_bound"]
                )

        elif status == "uncertain":

            uncertain_cases += 1

            assert result["recommended_route_id"] is None

        print("\nPASS - Route ranking checks")

    print("\n" + "=" * 65)
    print("FINAL VALIDATION SUMMARY")
    print("=" * 65)

    print("Test cases:", len(TEST_CASES))

    print(
        "Multiple-route cases:",
        multiple_route_cases,
    )

    print(
        "Comparable cases:",
        comparable_cases,
    )

    print(
        "Confirmed recommendations:",
        confirmed_cases,
    )

    print(
        "Uncertain recommendations:",
        uncertain_cases,
    )

    assert multiple_route_cases > 0, (
        "OSRM returned no alternative itineraries"
    )

    assert comparable_cases > 0, (
        "No case has at least two eligible routes"
    )

    print(
        "\nALL MULTIPLE ROUTE RECOMMENDATION TESTS PASSED"
    )


if __name__ == "__main__":
    asyncio.run(main())