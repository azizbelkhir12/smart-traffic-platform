from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.road_snapping_service import (
    road_snapping_service,
)


TEST_LOCATIONS = [
    ("Central Tunis departure", 36.8002, 10.1610),
    ("Central Tunis destination", 36.8188, 10.1658),
    ("Bardo", 36.8090, 10.1340),
    ("Tunis Centre", 36.8000, 10.1800),
    ("El Menzah", 36.8450, 10.1650),
    ("Lafayette", 36.8150, 10.1800),
]

SEARCH_RADII = [
    50,
    100,
    150,
    200,
    500,
    1000,
]


def main():

    print("Loading SUMO network...")

    network = routing_network_service.get_network()

    print(
        "Network boundaries:",
        network.getBoundary(),
    )

    for name, latitude, longitude in TEST_LOCATIONS:

        print("\n" + "=" * 60)
        print("LOCATION:", name)

        print("Latitude:", latitude)
        print("Longitude:", longitude)

        x, y = network.convertLonLat2XY(
            longitude,
            latitude,
        )

        print("SUMO X:", round(x, 2))
        print("SUMO Y:", round(y, 2))

        found = False

        for radius in SEARCH_RADII:

            result = road_snapping_service.snap(
                latitude=latitude,
                longitude=longitude,
                radius=radius,
                max_candidates=5,
            )

            candidates = result["candidates"]

            print(
                f"Radius {radius} m:",
                len(candidates),
                "candidates",
            )

            if not candidates:
                continue

            nearest = candidates[0]

            print("\nNearest passenger road:")

            print(
                "Edge:",
                nearest["edge_id"],
            )

            print(
                "Lane:",
                nearest["lane_id"],
            )

            print(
                "Actual distance:",
                round(nearest["distance_m"], 2),
                "m",
            )

            print(
                "Snapped latitude:",
                nearest["snapped_latitude"],
            )

            print(
                "Snapped longitude:",
                nearest["snapped_longitude"],
            )

            print(
                "Position:",
                round(
                    nearest["position_fraction"] * 100,
                    2,
                ),
                "%",
            )

            found = True

            break

        if not found:

            print(
                "WARNING - No passenger road "
                "within 1000 metres"
            )

    print("\nROAD SNAPPING DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()