import asyncio

from uuid import UUID

from app.core.database import SessionLocal

from app.services.routing_service import (
    routing_service,
)

from app.services.camera_coverage_service import (
    camera_coverage_service,
)

from app.repositories.route_repository import (
    route_repository,
)


RUN_ID = UUID(
    "60f06c97-1490-4e5f-810b-8a450859338e"
)


async def main():

    routes = await routing_service.get_routes(
        start_lat=36.8002,
        start_lng=10.1610,
        end_lat=36.8188,
        end_lng=10.1658,
    )

    with SessionLocal() as db:

        run, source = (
            route_repository.get_traffic_run(
                db,
                RUN_ID,
            )
        )

        camera_geometry = (
            camera_coverage_service.get_coverage(
                run.camera_id
            )
        )

        print(f"Run: {run.id}")
        print(f"Scenario: {run.scenario}")
        print(f"Camera: {run.camera_id}")
        print(f"Data origin: {source.data_origin}")
        print(f"Routes: {len(routes)}")

        for route in routes:

            route_geometry = {
                "type": "LineString",
                "coordinates": [
                    [lng, lat]
                    for lat, lng
                    in route["coordinates"]
                ],
            }

            candidates = (
                route_repository.get_candidate_segments(
                    db=db,
                    run_id=RUN_ID,
                    route_geometry=route_geometry,
                    camera_geometry=camera_geometry,
                )
            )

            print("\n" + "=" * 50)

            print(f"Route: {route['id']}")
            print(f"Distance: {route['distance']} km")
            print(f"Duration: {route['duration']} min")
            print(f"Candidates: {len(candidates)}")

            for segment in candidates:

                congestion = float(
                    segment["average_congestion"]
                )

                visible_length = (
                    segment["visible_length_m"]
                )

                distance = (
                    segment["distance_to_route_m"]
                )

                assert 0 <= congestion <= 1
                assert visible_length > 0
                assert segment["valid_observations"] > 0
                assert distance <= 8.0001

                print(
                    f"\nEdge: {segment['edge_id']}"
                )

                print(
                    f"  Congestion: "
                    f"{congestion * 100:.2f}%"
                )

                print(
                    f"  Visible length: "
                    f"{visible_length:.2f} m"
                )

                print(
                    f"  Distance to route: "
                    f"{distance:.2f} m"
                )

                print(
                    f"  Valid observations: "
                    f"{segment['valid_observations']}"
                )

        print("\nROUTE REPOSITORY CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())