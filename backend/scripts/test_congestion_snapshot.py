import math

from uuid import UUID

from app.core.database import SessionLocal

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.routing_network_service import (
    routing_network_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


def main():

    print("Loading congestion snapshot...")

    with SessionLocal() as db:

        result = (
            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=SIMULATION_TIME,
            )
        )

    print("\nSNAPSHOT INFORMATION")
    print("=" * 60)

    print("Run ID:", result["run_id"])

    print("Scenario:", result["scenario"])

    print(
        "Simulation time:",
        result["simulation_time"],
    )

    print(
        "Network ID:",
        result["network_id"],
    )

    print(
        "Data origin:",
        result["data_origin"],
    )

    print(
        "Acquisition method:",
        result["acquisition_method"],
    )

    print(
        "Observation scope:",
        result["observation_scope"],
    )

    print("\nNETWORK COVERAGE")
    print("=" * 60)

    print(
        "Total network edges:",
        result["total_network_edges"],
    )

    print(
        "Database observations:",
        result["database_observation_count"],
    )

    print(
        "Observed edges:",
        result["observed_edges"],
    )

    print(
        "Missing edges:",
        result["missing_edge_count"],
    )

    print(
        "Coverage:",
        round(
            result["coverage_percentage"],
            2,
        ),
        "%",
    )

    assert result["total_network_edges"] == 50129

    assert result["database_observation_count"] == 50129

    assert result["observed_edges"] == 50129

    assert result["missing_edge_count"] == 0

    assert math.isclose(
        result["coverage_percentage"],
        100.0,
    )

    print("\nPASS - Complete network coverage")

    # Validate source and observation scope

    assert result["data_origin"] == "simulated"

    assert result["acquisition_method"] == "traci"

    assert result["observation_scope"] == "full_edge"

    print("PASS - Traffic source validation")

    # Validate all road identifiers

    network_edges = (
        routing_network_service.get_passenger_edges()
    )

    traffic = result["traffic_by_edge"]

    assert set(traffic) == set(network_edges)

    print("PASS - Exact edge association")

    # Validate congestion values

    for edge_id, observation in traffic.items():

        congestion = observation["congestion_index"]

        assert math.isfinite(congestion)

        assert 0 <= congestion <= 1

        assert observation["edge_id"] == edge_id

        assert observation["length_m"] > 0

    print("PASS - Valid congestion measurements")

    # Congestion distribution

    print("\nCONGESTION DISTRIBUTION")
    print("=" * 60)

    distribution = result["congestion_distribution"]

    for level, count in distribution.items():

        print(f"{level.capitalize()}: {count}")

    assert sum(
        distribution.values()
    ) == result["observed_edges"]

    print(
        "\nAverage edge congestion:",
        round(
            result["average_edge_congestion"] * 100,
            4,
        ),
        "%",
    )

    print(
        "Maximum congestion:",
        round(
            result["maximum_congestion"] * 100,
            2,
        ),
        "%",
    )

    # Most congested road segments

    ranked_edges = sorted(
        traffic.values(),
        key=lambda item: item["congestion_index"],
        reverse=True,
    )

    print("\nTOP 10 CONGESTED ROADS")
    print("=" * 60)

    for index, edge in enumerate(
        ranked_edges[:10],
        start=1,
    ):

        print(
            f"{index}. {edge['edge_id']} | "
            f"{edge['congestion_index'] * 100:.2f}% | "
            f"{edge['congestion_level']} | "
            f"Vehicles: {edge['vehicle_count']}"
        )

    # Check previously identified congested road

    known_edge = traffic["1225665269"]

    assert math.isclose(
        known_edge["congestion_index"],
        0.602,
        abs_tol=1e-6,
    )

    print("\nPASS - Known congestion observation")

    # Validate invalid timestamp handling

    with SessionLocal() as db:

        try:

            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=-1,
            )

        except ValueError:

            print("PASS - Invalid timestamp rejected")

        else:

            raise AssertionError(
                "Invalid timestamp accepted"
            )

    # Validate unavailable snapshot handling

    with SessionLocal() as db:

        try:

            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=RUN_ID,
                simulation_time=999999.0,
            )

        except ValueError:

            print("PASS - Unavailable snapshot rejected")

        else:

            raise AssertionError(
                "Unavailable snapshot accepted"
            )

    print(
        "\nALL CONGESTION SNAPSHOT TESTS PASSED"
    )


if __name__ == "__main__":
    main()