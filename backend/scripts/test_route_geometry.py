import math

from app.services.route_geometry_service import (
    route_geometry_service,
)


service = route_geometry_service


def main():

    shape = [
        (0, 0),
        (100, 0),
        (100, 100),
    ]

    # Test 1: Complete road length.

    assert service.shape_length(shape) == 200

    print("PASS - Shape length")

    # Test 2: Complete geometry.

    result = service.clip_shape(shape)

    assert result == shape

    print("PASS - Complete geometry")

    # Test 3: Partial departure road.

    result = service.clip_shape(
        shape,
        start_fraction=0.25,
    )

    assert result == [
        (50, 0),
        (100, 0),
        (100, 100),
    ]

    print("PASS - Partial departure geometry")

    # Test 4: Partial destination road.

    result = service.clip_shape(
        shape,
        end_fraction=0.75,
    )

    assert result == [
        (0, 0),
        (100, 0),
        (100, 50),
    ]

    print("PASS - Partial destination geometry")

    # Test 5: Both endpoints on same road.

    result = service.clip_shape(
        shape,
        start_fraction=0.25,
        end_fraction=0.75,
    )

    assert result == [
        (50, 0),
        (100, 0),
        (100, 50),
    ]

    assert math.isclose(
        service.shape_length(result),
        100,
    )

    print("PASS - Same road partial geometry")

    # Test 6: Zero-length travelled portion.

    result = service.clip_shape(
        shape,
        start_fraction=1,
        end_fraction=1,
    )

    assert result == [(100, 100)]

    print("PASS - Zero-length portion")

    # Test 7: Duplicate shape vertices.

    result = service.clip_shape([
        (0, 0),
        (0, 0),
        (100, 0),
    ])

    assert result == [
        (0, 0),
        (100, 0),
    ]

    print("PASS - Duplicate vertices removed")

    # Test 8: Invalid clipping fractions.

    try:

        service.clip_shape(
            shape,
            start_fraction=0.8,
            end_fraction=0.2,
        )

    except ValueError:

        print("PASS - Invalid fractions rejected")

    else:

        raise AssertionError(
            "Invalid clipping accepted"
        )

    print("\nALL ROUTE GEOMETRY TESTS PASSED")


if __name__ == "__main__":
    main()