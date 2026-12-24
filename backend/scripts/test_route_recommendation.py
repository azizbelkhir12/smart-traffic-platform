from app.services.route_recommendation_service import (
    route_recommendation_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
)


service = route_recommendation_service


def create_route(
    route_id,
    distance,
    duration,
    congestion,
    coverage=100,
):

    total_length = distance * 1000

    matched_length = (
        total_length * coverage / 100
    )

    segments = []

    if matched_length > 0:

        segments.append({
            "matched_length_m": matched_length,
            "congestion_index": congestion,
        })

    traffic = route_congestion_service.calculate({
        "route_id": route_id,
        "route_length_m": total_length,
        "matched_segments": segments,
    })

    return {
        "id": route_id,
        "distance": distance,
        "duration": duration,
        "traffic": traffic,
    }


def main():

    # Test 1: Congestion is the only ranking criterion.

    routes = [
        create_route(0, 4.2, 6, 0.42),
        create_route(1, 5.1, 9, 0.12),
        create_route(2, 3.8, 5, 0.65),
    ]

    result = service.rank_routes(routes)

    assert result["recommended_route_id"] == 1
    assert result["recommendation_status"] == "confirmed"

    assert [
        route["id"]
        for route in result["routes"]
    ] == [1, 0, 2]

    print("PASS - Congestion-based ranking")

    # Test 2: Partial coverage with clear winner.

    routes = [
        create_route(0, 4, 5, 0.10, 95),
        create_route(1, 4, 5, 0.60, 95),
    ]

    result = service.rank_routes(routes)

    assert result["recommended_route_id"] == 0

    print("PASS - Confirmed partial coverage")

    # Test 3: Overlapping uncertainty bounds.

    routes = [
        create_route(0, 4, 5, 0.10, 90),
        create_route(1, 4, 5, 0.12, 90),
    ]

    result = service.rank_routes(routes)

    assert result["preferred_route_id"] == 0
    assert result["recommended_route_id"] is None
    assert result["recommendation_status"] == "uncertain"

    print("PASS - Overlapping uncertainty")

    # Test 4: Insufficient coverage.

    routes = [
        create_route(0, 4, 5, 0.10, 20),
        create_route(1, 4, 5, 0.20, 30),
    ]

    result = service.rank_routes(routes)

    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "insufficient_data"
    )

    print("PASS - Insufficient coverage")

    # Test 5: Single itinerary.

    routes = [
        create_route(0, 4, 5, 0.10),
    ]

    result = service.rank_routes(routes)

    assert result["preferred_route_id"] == 0
    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "single_route"
    )

    print("PASS - Single itinerary")

    # Test 6: Equal congestion.
    # Travel time must not break the tie.

    routes = [
        create_route(0, 4, 10, 0.20),
        create_route(1, 4, 5, 0.20),
    ]

    result = service.rank_routes(routes)

    assert result["recommended_route_id"] is None
    assert result["recommendation_status"] == "uncertain"

    print("PASS - Equal congestion")

    # Test 7: Unknown competitor.

    routes = [
        create_route(0, 4, 5, 0.10),
        create_route(1, 4, 5, 0.0, 0),
    ]

    result = service.rank_routes(routes)

    assert result["preferred_route_id"] == 0
    assert result["recommended_route_id"] is None
    assert result["recommendation_status"] == "uncertain"

    print("PASS - Unknown competitor")

    # Test 8: No available routes.

    try:

        service.rank_routes([])

    except ValueError:

        print("PASS - No available routes")

    else:

        raise AssertionError(
            "Empty routes were accepted"
        )

    print(
        "\nALL ROUTE RECOMMENDATION TESTS PASSED"
    )


if __name__ == "__main__":
    main()