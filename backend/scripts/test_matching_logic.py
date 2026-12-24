import numpy as np

from app.services.route_matching_service import (
    route_matching_service,
)


service = route_matching_service


def create_candidate(segment_id, coordinates):

    geometry = {
        "type": "LineString",
        "coordinates": coordinates,
    }

    return {
        "road_segment_id": segment_id,
        "edge_id": f"test_edge_{segment_id}",
        "average_congestion": 0.65,
        "valid_observations": 20,
        "full_geometry": geometry,
        "visible_geometry": geometry,
    }


def main():

    point = np.array([50.0, 0.0])
    direction = np.array([1.0, 0.0])

    cases = [
        (
            "Same direction",
            [create_candidate(1, [[0, 2], [100, 2]])],
            True,
        ),
        (
            "Opposite direction",
            [create_candidate(2, [[100, 2], [0, 2]])],
            False,
        ),
        (
            "Perpendicular road",
            [create_candidate(3, [[50, -20], [50, 20]])],
            False,
        ),
        (
            "Distant road",
            [create_candidate(4, [[0, 20], [100, 20]])],
            False,
        ),
        (
            "Ambiguous parallel roads",
            [
                create_candidate(5, [[0, 2], [100, 2]]),
                create_candidate(6, [[0, 2.5], [100, 2.5]]),
            ],
            False,
        ),
        (
            "No observations",
            [],
            False,
        ),
    ]

    for name, candidates, expected in cases:

        result = service.match_sample(
            point,
            direction,
            candidates,
        )

        accepted = result is not None

        assert accepted == expected, (
            f"{name}: expected {expected}, "
            f"received {accepted}"
        )

        print(f"PASS - {name}")

    print("\nALL MATCHING LOGIC TESTS PASSED")


if __name__ == "__main__":
    main()