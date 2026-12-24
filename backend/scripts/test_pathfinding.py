import math

from app.services.pathfinding_service import (
    pathfinding_service,
)


service = pathfinding_service


def main():

    adjacency = {
        "START": ("A", "B"),
        "A": ("END",),
        "B": ("END",),
        "END": (),
    }

    lengths = {
        "START": 100,
        "A": 500,
        "B": 800,
        "END": 100,
    }

    congestion = {
        "START": 0.0,
        "A": 0.8,
        "B": 0.1,
        "END": 0.0,
    }

    # Test 1: Shortest distance

    result = service.find_path(
        adjacency,
        lengths,
        congestion,
        "START",
        "END",
        penalty=0,
    )

    assert result["edge_ids"] == [
        "START", "A", "END"
    ]

    assert result["distance_m"] == 700

    print("PASS - Shortest distance")

    # Test 2: Congestion-aware routing

    result = service.find_path(
        adjacency,
        lengths,
        congestion,
        "START",
        "END",
        penalty=5,
    )

    assert result["edge_ids"] == [
        "START", "B", "END"
    ]

    assert result["distance_m"] == 1000

    print("PASS - Congestion-aware path")

    # Test 3: Partial departure and destination

    result = service.find_path(
        adjacency,
        lengths,
        congestion,
        "START",
        "END",
        start_offset_m=40,
        end_offset_m=30,
        penalty=0,
    )

    assert result["distance_m"] == 590

    assert result["segments"][0][
        "travelled_length_m"
    ] == 60

    assert result["segments"][-1][
        "travelled_length_m"
    ] == 30

    print("PASS - Partial edge distances")

    # Test 4: Same directed road

    result = service.find_path(
        adjacency,
        lengths,
        congestion,
        "A",
        "A",
        start_offset_m=100,
        end_offset_m=350,
    )

    assert result["edge_ids"] == ["A"]

    assert result["distance_m"] == 250

    print("PASS - Same directed road")

    # Test 5: Unreachable destination

    result = service.find_path(
        adjacency,
        lengths,
        congestion,
        "END",
        "START",
    )

    assert result is None

    print("PASS - Unreachable destination")

    # Test 6: Unknown congestion

    unknown_cost = service.calculate_cost(
        length_m=100,
        congestion=None,
        penalty=5,
    )

    free_cost = service.calculate_cost(
        length_m=100,
        congestion=0.0,
        penalty=5,
    )

    assert unknown_cost > free_cost

    print("PASS - Unknown congestion penalty")

    # Test 7: Invalid departure offset

    try:

        service.find_path(
            adjacency,
            lengths,
            congestion,
            "START",
            "END",
            start_offset_m=200,
        )

    except ValueError:

        print("PASS - Invalid departure offset")

    else:

        raise AssertionError(
            "Invalid offset accepted"
        )

    # Test 8: Destination behind departure
    # on the same road requires a legal cycle.

    result = service.find_path(
        adjacency={
            "A": ("B",),
            "B": ("A",),
        },
        edge_lengths={
            "A": 100,
            "B": 200,
        },
        congestion_by_edge={
            "A": 0.0,
            "B": 0.0,
        },
        start_edge="A",
        end_edge="A",
        start_offset_m=80,
        end_offset_m=20,
        penalty=0,
    )

    assert result["edge_ids"] == [
        "A", "B", "A"
    ]

    assert result["distance_m"] == 240

    print("PASS - Same road reverse position")

    # Test 9: Cost calculation

    cost = service.calculate_cost(
        length_m=500,
        congestion=0.6,
        penalty=5,
    )

    assert math.isclose(cost, 2000)

    print("PASS - Weighted cost calculation")

    print("\nALL PATHFINDING TESTS PASSED")


if __name__ == "__main__":
    main()