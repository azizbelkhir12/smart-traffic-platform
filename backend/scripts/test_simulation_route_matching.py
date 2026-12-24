import asyncio
import math
from uuid import UUID

from app.core.database import SessionLocal

from app.services.routing_service import (
    routing_service,
)

from app.services.route_matching_service import (
    route_matching_service,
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

    print("Routes:", len(routes))

    with SessionLocal() as db:

        for route in routes:

            result = (
                route_matching_service
                .match_simulation_route(
                    db=db,
                    route=route,
                    run_id=RUN_ID,
                    simulation_time=SIMULATION_TIME,
                )
            )

            print("\n" + "=" * 60)

            print("Route:", result["route_id"])

            print("Scenario:", result["scenario"])

            print(
                "Simulation time:",
                result["simulation_time"],
            )

            print(
                "Route length:",
                round(result["route_length_m"], 2),
                "m",
            )

            print(
                "Candidate segments:",
                result["candidate_count"],
            )

            print(
                "Matched segments:",
                result["matched_segment_count"],
            )

            print(
                "Matched length:",
                round(result["matched_length_m"], 2),
                "m",
            )

            print(
                "Unmatched length:",
                round(result["unmatched_length_m"], 2),
                "m",
            )

            print(
                "Coverage:",
                round(result["coverage_percentage"], 2),
                "%",
            )

            assert result["route_length_m"] > 0

            assert result["candidate_count"] > 0

            assert result["matched_segment_count"] > 0

            assert result["matched_length_m"] > 0

            assert (
                0 <= result["coverage_percentage"] <= 100
            )

            assert (
                result["matched_segment_count"]
                <= result["candidate_count"]
            )

            assert (
                result["matched_length_m"]
                <= result["route_length_m"] + 1e-6
            )

            assert math.isclose(
                result["matched_length_m"]
                + result["unmatched_length_m"],
                result["route_length_m"],
                abs_tol=1e-6,
            )

            assert result["data_origin"] == "simulated"

            assert result["acquisition_method"] == "traci"

            assert result["observation_scope"] == "full_edge"

            matched_segments = result["matched_segments"]

            for segment in matched_segments:

                assert (
                    0 <= segment["congestion_index"] <= 1
                )

                assert segment["matched_length_m"] > 0

            congested_segments = [
                segment
                for segment in matched_segments
                if segment["congestion_index"] >= 0.25
            ]

            print(
                "\nConfirmed congested segments:",
                len(congested_segments),
            )

            for segment in congested_segments:

                print(
                    "Edge:",
                    segment["edge_id"],
                )

                print(
                    "  Congestion:",
                    round(
                        segment["congestion_index"] * 100,
                        2,
                    ),
                    "%",
                )

                print(
                    "  Matched length:",
                    round(
                        segment["matched_length_m"],
                        2,
                    ),
                    "m",
                )

        print(
            "\nALL SIMULATION ROUTE MATCHING TESTS PASSED"
        )


if __name__ == "__main__":
    asyncio.run(main())