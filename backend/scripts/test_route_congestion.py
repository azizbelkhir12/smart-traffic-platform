import math

from app.services.route_congestion_service import (
    route_congestion_service,
)


service = route_congestion_service


def create_result(total_length, segments):

    return {
        "route_id": 0,
        "route_length_m": total_length,
        "matched_segments": [
            {
                "matched_length_m": length,
                "congestion_index": congestion,
            }
            for length, congestion in segments
        ],
    }


def main():

    # Test 1: Completely free route

    result = service.calculate(
        create_result(
            1000,
            [(1000, 0.0)],
        )
    )

    assert result["congestion_score"] == 0.0
    assert result["coverage_percentage"] == 100
    assert result["congestion_level"] == "free"
    assert result["eligible_for_recommendation"]

    print("PASS - Free route")

    # Test 2: Length-weighted congestion

    result = service.calculate(
        create_result(
            1000,
            [
                (500, 0.10),
                (300, 0.60),
                (200, 0.80),
            ],
        )
    )

    assert math.isclose(
        result["congestion_score"],
        0.39,
    )

    assert result["congestion_level"] == "moderate"

    assert result["congested_length_m"] == 500

    print("PASS - Length-weighted congestion")

    # Test 3: Sufficient partial coverage

    result = service.calculate(
        create_result(
            1000,
            [(950, 0.40)],
        )
    )

    assert result["coverage_percentage"] == 95

    assert result["eligible_for_recommendation"]

    assert math.isclose(
        result["congestion_score"],
        0.40,
    )

    assert math.isclose(
        result["congestion_lower_bound"],
        0.38,
    )

    assert math.isclose(
        result["congestion_upper_bound"],
        0.43,
    )

    print("PASS - Sufficient partial coverage")

    # Test 4: Insufficient coverage

    result = service.calculate(
        create_result(
            1000,
            [(300, 0.10)],
        )
    )

    assert result["coverage_percentage"] == 30

    assert not result["eligible_for_recommendation"]

    assert result["status"] == "insufficient_coverage"

    print("PASS - Insufficient coverage")

    # Test 5: No congestion observations

    result = service.calculate(
        create_result(1000, [])
    )

    assert result["congestion_score"] is None

    assert result["coverage_percentage"] == 0

    assert not result["eligible_for_recommendation"]

    assert result["congestion_lower_bound"] == 0

    assert result["congestion_upper_bound"] == 1

    print("PASS - Unavailable congestion")

    # Test 6: Invalid matched length

    try:

        service.calculate(
            create_result(
                1000,
                [(1200, 0.40)],
            )
        )

    except ValueError:

        print("PASS - Invalid matched length")

    else:

        raise AssertionError(
            "Invalid matched length was accepted"
        )

    print("\nALL ROUTE CONGESTION TESTS PASSED")


if __name__ == "__main__":
    main()