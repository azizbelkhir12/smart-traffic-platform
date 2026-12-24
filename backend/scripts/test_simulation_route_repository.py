import asyncio
from uuid import UUID

from app.core.database import SessionLocal
from app.core.routing_config import MATCHING_DISTANCE_METERS
from app.repositories.route_repository import route_repository
from app.services.routing_service import routing_service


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

        snapshot = route_repository.get_simulation_snapshot(
            db,
            RUN_ID,
            SIMULATION_TIME,
        )

        print("Scenario:", snapshot["scenario"])
        print("Simulation time:", SIMULATION_TIME)
        print("Observations:", snapshot["observation_count"])
        print("Routes:", len(routes))

        assert snapshot["observation_count"] == 50129

        for route in routes:

            geometry = {
                "type": "LineString",
                "coordinates": [
                    [lng, lat]
                    for lat, lng in route["coordinates"]
                ],
            }

            candidates = (
                route_repository
                .get_simulation_candidate_segments(
                    db=db,
                    run_id=RUN_ID,
                    simulation_time=SIMULATION_TIME,
                    route_geometry=geometry,
                )
            )

            print("\n" + "=" * 50)
            print("Route:", route["id"])
            print("Distance:", route["distance"], "km")
            print("Candidate segments:", len(candidates))

            congested = [
                segment
                for segment in candidates
                if segment["average_congestion"] >= 0.25
            ]

            print("Congested candidates:", len(congested))

            assert len(candidates) > 0

            for segment in candidates:

                assert 0 <= segment["average_congestion"] <= 1

                assert (
                    segment["distance_to_route_m"]
                    <= MATCHING_DISTANCE_METERS + 0.0001
                )

            for segment in congested[:10]:

                print(
                    segment["edge_id"],
                    "Congestion:",
                    round(
                        segment["average_congestion"] * 100,
                        2,
                    ),
                    "%",
                )

        print("\nALL SIMULATION REPOSITORY TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())