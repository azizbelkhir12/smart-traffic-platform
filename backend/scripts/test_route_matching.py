import asyncio
import json

from uuid import UUID

import numpy as np

from app.core.database import SessionLocal

from app.services.routing_service import (
    routing_service,
)

from app.services.route_matching_service import (
    route_matching_service,
)


RUN_ID = UUID(
    "60f06c97-1490-4e5f-810b-8a450859338e"
)


def test_directions():

    service = route_matching_service

    forward = np.array([1.0, 0.0])
    backward = np.array([-1.0, 0.0])
    perpendicular = np.array([0.0, 1.0])

    assert service.angle_difference(
        forward,
        forward,
    ) == 0.0

    assert service.angle_difference(
        forward,
        backward,
    ) == 180.0

    assert service.angle_difference(
        forward,
        perpendicular,
    ) == 90.0

    print("DIRECTION TESTS PASSED")


async def main():

    test_directions()

    routes = await routing_service.get_routes(
        start_lat=36.8002,
        start_lng=10.1610,
        end_lat=36.8188,
        end_lng=10.1658,
    )

    with SessionLocal() as db:

        for route in routes:

            result = (
                route_matching_service.match_route(
                    db,
                    route,
                    RUN_ID,
                )
            )

            print("\n" + "=" * 50)

            print(
                json.dumps(
                    result,
                    indent=4,
                )
            )

            assert (
                0 <= result["coverage_percentage"]
                <= 100.000001
            )

            assert (
                result["matched_length_m"]
                <= result["route_length_m"] + 1e-6
            )

            for segment in result["matched_segments"]:

                assert (
                    0 <= segment["congestion_index"] <= 1
                )

                assert segment["matched_length_m"] >= 5

    print("\nROUTE MATCHING CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())