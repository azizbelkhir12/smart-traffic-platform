import asyncio
import json

from uuid import UUID

from app.core.database import SessionLocal

from app.services.routing_service import (
    routing_service,
)

from app.services.route_matching_service import (
    route_matching_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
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

        for route in routes:

            matching = (
                route_matching_service.match_simulation_route(
                    db=db,
                    route=route,
                    run_id=RUN_ID,
                    simulation_time=SIMULATION_TIME,
                )
            )

            result = (
                route_congestion_service.calculate(
                    matching
                )
            )

            print("\n" + "=" * 60)

            print(
                json.dumps(
                    result,
                    indent=4,
                )
            )

            score = result["congestion_score"]

            assert score is not None

            assert 0 <= score <= 1

            assert (
                result["congestion_lower_bound"]
                <= score
                <= result["congestion_upper_bound"]
            )

            assert result["eligible_for_recommendation"]

            print(
                "\nCongestion score:",
                round(score * 100, 2),
                "%",
            )

            print(
                "Coverage:",
                round(
                    result["coverage_percentage"],
                    2,
                ),
                "%",
            )

            print(
                "Eligible:",
                result["eligible_for_recommendation"],
            )

    print("\nALL SIMULATION CONGESTION TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())