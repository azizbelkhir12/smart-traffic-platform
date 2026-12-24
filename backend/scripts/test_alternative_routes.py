import math

from app.services.alternative_route_service import (
    alternative_route_service,
)


def main():

    service = alternative_route_service

    adjacency = {
        "START": ("A", "B", "C"),
        "A": ("END",),
        "B": ("END",),
        "C": ("END",),
        "END": (),
    }

    lengths = {
        "START": 100,
        "A": 500,
        "B": 800,
        "C": 2000,
        "END": 100,
    }

    congestion = {
        "START": 0.0,
        "A": 0.8,
        "B": 0.1,
        "C": 0.0,
        "END": 0.0,
    }

    parameters = {
        "adjacency": adjacency,
        "edge_lengths": lengths,
        "congestion_by_edge": congestion,
        "start_edge": "START",
        "end_edge": "END",
    }

    result = service.generate_paths(
        **parameters
    )

    routes = result["routes"]

    # Test 1: Multiple alternatives

    assert len(routes) == 2

    assert result["status"] == "multiple_routes"

    print("PASS - Multiple alternatives")

    # Test 2: Shortest baseline

    assert routes[0]["edge_ids"] == [
        "START", "A", "END"
    ]

    assert routes[0]["distance_m"] == 700

    print("PASS - Shortest baseline preserved")

    # Test 3: Less congested alternative

    assert routes[1]["edge_ids"] == [
        "START", "B", "END"
    ]

    assert (
        routes[1]["traffic"]["congestion_score"]
        < routes[0]["traffic"]["congestion_score"]
    )

    print("PASS - Less congested alternative")

    # Test 4: Duplicate elimination

    signatures = {
        tuple(route["edge_ids"])
        for route in routes
    }

    assert len(signatures) == len(routes)

    assert result["statistics"]["duplicates"] > 0

    print("PASS - Duplicate elimination")

    # Test 5: Maximum detour

    assert math.isclose(
        result["maximum_distance_m"],
        1050,
    )

    for route in routes:

        assert route["distance_m"] <= (
            result["maximum_distance_m"]
        )

        assert "C" not in route["edge_ids"]

    assert (
        result["statistics"]["excessive_detours"] > 0
    )

    print("PASS - Excessive detour rejected")

    # Test 6: Road exclusion independently
    # generates an alternative.

    result = service.generate_paths(
        **parameters,
        penalties=(0,),
    )

    assert len(result["routes"]) == 2

    assert any(
        route["generation_method"] == "road_exclusion"
        for route in result["routes"]
    )

    print("PASS - Road exclusion")

    # Test 7: Original graph unchanged

    assert adjacency["START"] == (
        "A", "B", "C"
    )

    print("PASS - Original graph preserved")

    # Test 8: Maximum route count

    result = service.generate_paths(
        **parameters,
        max_routes=1,
    )

    assert len(result["routes"]) == 1

    print("PASS - Maximum route count")

    # Test 9: Single feasible itinerary

    result = service.generate_paths(
        adjacency={
            "START": ("A",),
            "A": ("END",),
            "END": (),
        },

        edge_lengths=lengths,

        congestion_by_edge=congestion,

        start_edge="START",

        end_edge="END",
    )

    assert result["status"] == "single_route"

    assert len(result["routes"]) == 1

    print("PASS - Single feasible itinerary")

    # Test 10: Unreachable destination

    result = service.generate_paths(
        adjacency=adjacency,

        edge_lengths=lengths,

        congestion_by_edge=congestion,

        start_edge="END",

        end_edge="START",
    )

    assert result["status"] == "unreachable"

    assert result["routes"] == []

    print("PASS - Unreachable destination")

    # Test 11: Complete traffic coverage

    for route in routes:

        assert math.isclose(
            route["traffic"]["coverage_percentage"],
            100.0,
        )

    print("PASS - Complete traffic coverage")

    print("\nALL ALTERNATIVE ROUTE TESTS PASSED")


if __name__ == "__main__":
    main()