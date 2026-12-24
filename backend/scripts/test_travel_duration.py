import math

from app.services.travel_duration_service import (
    travel_duration_service,
)


service = travel_duration_service


def main():

    # Test 1: Normal observed speed.

    result = service.estimate_segment(
        travelled_length_m=1000,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 5,
            "average_speed_kmh": 30,
        },
    )

    assert math.isclose(
        result["duration_seconds"],
        120,
    )

    assert result["speed_source"] == "observed"

    print("PASS - Observed speed duration")

    # Test 2: Empty road.

    result = service.estimate_segment(
        travelled_length_m=1000,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 0,
            "average_speed_kmh": None,
        },
    )

    assert math.isclose(
        result["duration_seconds"],
        72,
    )

    assert result["speed_source"] == (
        "reference_empty_road"
    )

    print("PASS - Empty road reference speed")

    # Test 3: Stopped vehicles.

    result = service.estimate_segment(
        travelled_length_m=100,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 10,
            "average_speed_kmh": 0,
        },
    )

    assert result["effective_speed_kmh"] == 5

    assert result["minimum_speed_applied"]

    assert math.isclose(
        result["duration_seconds"],
        72,
    )

    print("PASS - Stopped vehicle handling")

    # Test 4: Missing traffic observation.

    result = service.estimate_segment(
        travelled_length_m=1000,

        reference_speed_kmh=50,

        observation=None,
    )

    assert result["speed_source"] == (
        "reference_fallback"
    )

    assert math.isclose(
        result["duration_seconds"],
        72,
    )

    print("PASS - Missing observation fallback")

    # Test 5: Missing measured speed.

    result = service.estimate_segment(
        travelled_length_m=1000,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 3,
            "average_speed_kmh": None,
        },
    )

    assert result["speed_source"] == (
        "reference_fallback"
    )

    print("PASS - Missing speed fallback")

    # Test 6: Speed capped at reference speed.

    result = service.estimate_segment(
        travelled_length_m=1000,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 3,
            "average_speed_kmh": 80,
        },
    )

    assert result["effective_speed_kmh"] == 50

    print("PASS - Reference speed cap")

    # Test 7: Partial road distance.

    result = service.estimate_segment(
        travelled_length_m=250,

        reference_speed_kmh=50,

        observation={
            "vehicle_count": 2,
            "average_speed_kmh": 30,
        },
    )

    assert math.isclose(
        result["duration_seconds"],
        30,
    )

    print("PASS - Partial road duration")

    # Test 8: Zero travelled distance.

    result = service.estimate_segment(
        travelled_length_m=0,

        reference_speed_kmh=50,
    )

    assert result["duration_seconds"] == 0

    print("PASS - Zero travelled distance")

    # Test 9: Invalid reference speed.

    try:

        service.estimate_segment(
            travelled_length_m=1000,

            reference_speed_kmh=0,
        )

    except ValueError:

        print("PASS - Invalid speed rejected")

    else:

        raise AssertionError(
            "Invalid speed accepted"
        )

    # Test 10: Invalid distance.

    try:

        service.estimate_segment(
            travelled_length_m=-100,

            reference_speed_kmh=50,
        )

    except ValueError:

        print("PASS - Invalid distance rejected")

    else:

        raise AssertionError(
            "Invalid distance accepted"
        )

    print(
        "\nALL TRAVEL DURATION TESTS PASSED"
    )


if __name__ == "__main__":
    main()