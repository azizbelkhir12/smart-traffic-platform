import math

from app.services.route_recommendation_service import (
    route_recommendation_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
)


service = route_recommendation_service


def create_route(
    route_id,
    distance_m,
    congestion,
    coverage=100,
):

    matched_length = (
        distance_m * coverage / 100
    )

    segments = []

    if matched_length > 0:

        segments.append({
            "matched_length_m": matched_length,
            "congestion_index": congestion,
        })

    traffic = route_congestion_service.calculate({
        "route_id": route_id,
        "route_length_m": distance_m,
        "matched_segments": segments,
    })

    return {
        "route_id": route_id,
        "distance_m": distance_m,
        "traffic": traffic,
    }


def create_generation_result(routes):

    return {
        "status": (
            "multiple_routes"
            if len(routes) > 1
            else "single_route"
        ),

        "run_id": "test-run",

        "scenario": "test",

        "simulation_time": 1200.0,

        "data_origin": "simulated",

        "acquisition_method": "traci",

        "observation_scope": "full_edge",

        "candidate_count": len(routes),

        "routes": routes,
    }


def main():

    # Test 1:
    # Native SUMO route normalization.

    routes = [
        create_route(0, 1000, 0.4),
        create_route(1, 1300, 0.1),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] == 1

    assert result["recommendation_status"] == (
        "confirmed"
    )

    assert result["routes"][0]["id"] == 1

    assert math.isclose(
        result["routes"][0]["distance"],
        1.3,
    )

    assert result["routes"][0]["duration"] is None

    print("PASS - Native SUMO route normalization")

    # Test 2:
    # Congestion takes priority over distance.

    routes = [
        create_route(0, 1000, 0.5),
        create_route(1, 1500, 0.1),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] == 1

    print("PASS - Congestion priority")

    # Test 3:
    # Equal congestion, different distances.

    routes = [
        create_route(0, 3000, 0.0),
        create_route(1, 2500, 0.0),
        create_route(2, 2000, 0.2),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] == 1

    assert result["recommendation_status"] == (
        "confirmed_tie"
    )

    assert set(
        result["equally_congested_route_ids"]
    ) == {0, 1}

    print("PASS - Distance breaks congestion tie")

    # Test 4:
    # Equal congestion and equal distance.

    routes = [
        create_route(0, 2500, 0.0),
        create_route(1, 2500, 0.0),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "uncertain"
    )

    print("PASS - Equal congestion and distance")

    # Test 5:
    # Equal observed congestion with missing data.

    routes = [
        create_route(0, 2000, 0.1, 90),
        create_route(1, 2500, 0.1, 90),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "uncertain"
    )

    print("PASS - Partial coverage uncertainty")

    # Test 6:
    # Unknown competitor prevents confirmation.

    routes = [
        create_route(0, 2000, 0.0),
        create_route(1, 2500, 0.0),
        create_route(2, 1800, 0.0, 0),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "uncertain"
    )

    print("PASS - Unknown competitor")

    # Test 7:
    # No available native itinerary.

    result = service.recommend_network_routes({
        "status": "unreachable",
        "routes": [],
    })

    assert result["route_count"] == 0

    assert result["recommended_route_id"] is None

    assert result["recommendation_status"] == (
        "no_route"
    )

    print("PASS - No available native itinerary")

    # Test 8:
    # Duplicate route identifiers.

    routes = [
        create_route(0, 2000, 0.1),
        create_route(0, 2500, 0.2),
    ]

    try:

        service.recommend_network_routes(
            create_generation_result(routes)
        )

    except ValueError:

        print("PASS - Duplicate identifiers rejected")

    else:

        raise AssertionError(
            "Duplicate identifiers accepted"
        )

    # Test 9:
    # Simulation metadata preserved.

    routes = [
        create_route(0, 2000, 0.1),
        create_route(1, 2500, 0.2),
    ]

    result = service.recommend_network_routes(
        create_generation_result(routes)
    )

    assert result["routing_engine"] == "sumo"

    assert result["data_origin"] == "simulated"

    assert result["acquisition_method"] == "traci"

    assert result["observation_scope"] == "full_edge"

    assert result["simulation_time"] == 1200.0

    print("PASS - Simulation metadata preserved")

    print(
        "\nALL NETWORK RECOMMENDATION TESTS PASSED"
    )


if __name__ == "__main__":
    main()