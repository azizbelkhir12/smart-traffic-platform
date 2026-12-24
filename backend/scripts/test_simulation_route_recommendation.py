import asyncio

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


async def main():

    routes = await routing_service.get_routes(
        start_lat=36.8002,
        start_lng=10.1610,
        end_lat=36.8188,
        end_lng=10.1658,
    )

    assert routes, "No routes returned by OSRM"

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

    print("Routes:", result["route_count"])

    print(
        "Eligible routes:",
        result["eligible_route_count"],
    )

    print(
        "Ranking criterion:",
        result["ranking_criterion"],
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
        "Status:",
        result["recommendation_status"],
    )

    print(
        "Reason:",
        result["recommendation_reason"],
    )

    for route in result["routes"]:

        traffic = route["traffic"]

        print("\n" + "=" * 50)

        print("Route:", route["id"])
        print("Rank:", route["rank"])
        print("Distance:", route["distance"], "km")
        print("Duration:", route["duration"], "min")

        score = traffic["congestion_score"]

        print(
            "Congestion:",
            f"{score * 100:.2f}%"
            if score is not None
            else "Unavailable",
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

    assert result["ranking_criterion"] == "congestion"

    assert result["route_count"] == len(routes)

    assert result["eligible_route_count"] > 0

    if len(routes) == 1:

        assert result["recommendation_status"] == (
            "single_route"
        )

        assert result["recommended_route_id"] is None

    print(
        "\nALL SIMULATION RECOMMENDATION TESTS PASSED"
    )


if __name__ == "__main__":
    asyncio.run(main())