import math

from app.core.routing_config import (
    ROAD_SNAP_RADIUS_METERS,
    ROAD_SNAP_FALLBACK_RADIUS_METERS,
    MAX_ROAD_SNAP_CANDIDATES,
)

from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.road_snapping_service import (
    road_snapping_service,
)


TEST_LOCATIONS = [
    (
        "Central Tunis departure",
        36.8002,
        10.1610,
        "standard",
    ),
    (
        "Central Tunis destination",
        36.8188,
        10.1658,
        "standard",
    ),
    (
        "Bardo",
        36.8090,
        10.1340,
        "extended",
    ),
    (
        "Tunis Centre",
        36.8000,
        10.1800,
        "standard",
    ),
    (
        "El Menzah",
        36.8450,
        10.1650,
        "standard",
    ),
    (
        "Lafayette",
        36.8150,
        10.1800,
        "standard",
    ),
]


def main():

    print("Loading routing network...")

    network = routing_network_service.get_network()

    edges = (
        routing_network_service.get_passenger_edges()
    )

    adjacency = (
        routing_network_service.get_adjacency()
    )

    connection_count = sum(
        len(targets)
        for targets in adjacency.values()
    )

    print("Passenger edges:", len(edges))
    print("Directed connections:", connection_count)

    assert len(edges) == 50129
    assert connection_count == 151506

    assert (
        network
        is routing_network_service.get_network()
    )

    print("PASS - Network cache")

    # Controlled geometric projection

    projection = (
        road_snapping_service.project_point_to_shape(
            35,
            10,
            [(0, 0), (100, 0)],
        )
    )

    assert math.isclose(
        projection["distance_m"], 10
    )

    assert math.isclose(
        projection["shape_offset_m"], 35
    )

    print("PASS - Point projection")

    # Validate all selected locations

    standard_count = 0
    extended_count = 0

    for (
        name,
        latitude,
        longitude,
        expected_method,
    ) in TEST_LOCATIONS:

        print("\n" + "=" * 60)
        print("LOCATION:", name)

        result = road_snapping_service.snap_adaptive(
            latitude=latitude,
            longitude=longitude,
        )

        candidates = result["candidates"]

        assert candidates, (
            f"No road found near {name}"
        )

        assert result["status"] == "available"

        assert (
            result["snapping_method"]
            == expected_method
        )

        assert len(candidates) <= (
            MAX_ROAD_SNAP_CANDIDATES
        )

        assert result["candidate_count"] == len(
            candidates
        )

        distances = [
            candidate["distance_m"]
            for candidate in candidates
        ]

        assert distances == sorted(distances)

        assert len({
            candidate["edge_id"]
            for candidate in candidates
        }) == len(candidates)

        if expected_method == "standard":

            standard_count += 1

            assert result["warning"] is None

            assert result["search_radius_m"] == (
                ROAD_SNAP_RADIUS_METERS
            )

        else:

            extended_count += 1

            assert result["warning"] is not None

            assert distances[0] > (
                ROAD_SNAP_RADIUS_METERS
            )

            assert result["search_radius_m"] == (
                ROAD_SNAP_FALLBACK_RADIUS_METERS
            )

        for candidate in candidates:

            edge_id = candidate["edge_id"]

            assert edge_id in edges

            assert (
                0 <= candidate["distance_m"]
                <= result["search_radius_m"]
            )

            assert (
                0 <= candidate["position_fraction"]
                <= 1
            )

            assert (
                0 <= candidate["edge_offset_m"]
                <= candidate["edge_length_m"]
            )

        nearest = candidates[0]

        print("Status:", result["status"])
        print("Method:", result["snapping_method"])
        print("Candidates:", len(candidates))
        print("Nearest edge:", nearest["edge_id"])

        print(
            "Snapping distance:",
            round(nearest["distance_m"], 2),
            "m",
        )

        print(
            "Position:",
            round(
                nearest["position_fraction"] * 100,
                2,
            ),
            "%",
        )

        print("Warning:", result["warning"])

        print("PASS -", name)

    # Verify strict snapping remains unchanged

    strict_result = road_snapping_service.snap(
        latitude=36.8090,
        longitude=10.1340,
    )

    assert strict_result["candidate_count"] == 0

    print("\nPASS - Strict radius preserved")

    # Outside network

    result = road_snapping_service.snap_adaptive(
        latitude=36.95,
        longitude=10.35,
    )

    assert result["candidate_count"] == 0
    assert result["status"] == "unavailable"
    assert result["snapping_method"] is None
    assert result["warning"] is not None

    print("PASS - Outside network")

    # Invalid coordinates

    try:

        road_snapping_service.snap_adaptive(
            latitude=100,
            longitude=10,
        )

    except ValueError:

        print("PASS - Invalid GPS coordinates")

    else:

        raise AssertionError(
            "Invalid coordinates were accepted"
        )

    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)

    print("Locations:", len(TEST_LOCATIONS))
    print("Standard snapping:", standard_count)
    print("Extended snapping:", extended_count)

    print("\nALL ROAD SNAPPING TESTS PASSED")


if __name__ == "__main__":
    main()