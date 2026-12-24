import math
import json

from pathlib import Path
from uuid import UUID

from app.core.database import SessionLocal

from app.services.journey_planning_service import (
    journey_planning_service,
)

from app.services.route_geometry_service import (
    route_geometry_service,
)


RUN_ID = UUID(
    "21fb8724-345e-40e0-b565-271e8fc828eb"
)

SIMULATION_TIME = 1200.0


def main():

    print("Planning journey...")

    with SessionLocal() as db:

        result = journey_planning_service.plan_journey(
            db=db,

            start_lat=36.8002,
            start_lng=10.1610,

            end_lat=36.8188,
            end_lng=10.1658,

            run_id=RUN_ID,

            simulation_time=SIMULATION_TIME,
        )

    assert result["routes"]

    print("PASS - Journey generated")

    print("\nGenerating GPS geometries...")

    result = (
        route_geometry_service.enrich_recommendation(
            result
        )
    )

    for route in result["routes"]:

        coordinates = route["coordinates"]

        segments = route["geometry_segments"]

        assert len(coordinates) >= 2

        assert len(segments) == len(
            route["edge_ids"]
        )

        assert route["coordinate_count"] == len(
            coordinates
        )

        for latitude, longitude in coordinates:

            assert math.isfinite(latitude)

            assert math.isfinite(longitude)

            assert 36.70 <= latitude <= 36.95

            assert 10.00 <= longitude <= 10.30

        assert [
            segment["edge_id"]
            for segment in segments
        ] == route["edge_ids"]

        assert math.isclose(
            sum(
                segment["travelled_length_m"]
                for segment in segments
            ),
            route["distance_m"],
        )

        print("\nROUTE:", route["id"])

        print("Rank:", route["rank"])

        print("Recommended:", route["recommended"])

        print(
            "Road segments:",
            len(segments),
        )

        print(
            "GPS coordinates:",
            len(coordinates),
        )

        print(
            "First coordinate:",
            coordinates[0],
        )

        print(
            "Last coordinate:",
            coordinates[-1],
        )

        print("PASS - Route geometry validated")

    # All alternatives must share the same
    # departure and destination geometry.

    first_coordinates = [
        route["coordinates"][0]
        for route in result["routes"]
    ]

    last_coordinates = [
        route["coordinates"][-1]
        for route in result["routes"]
    ]

    assert all(
        point == first_coordinates[0]
        for point in first_coordinates
    )

    assert all(
        point == last_coordinates[0]
        for point in last_coordinates
    )

    print("\nPASS - Consistent route endpoints")

    # Export GeoJSON for inspection.
    # GeoJSON uses longitude, latitude.

    features = []

    for route in result["routes"]:

        features.append({
            "type": "Feature",

            "properties": {
                "route_id": route["id"],
                "rank": route["rank"],
                "recommended": route["recommended"],
                "distance_km": route["distance"],
                "congestion_index":
                    route["traffic"]["congestion_score"],
            },

            "geometry": {
                "type": "LineString",

                "coordinates": [
                    [longitude, latitude]

                    for latitude, longitude
                    in route["coordinates"]
                ],
            },
        })

    output_dir = Path(
        "simulation/routing_results"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        output_dir / "tunis_routes.geojson"
    )

    output_path.write_text(
        json.dumps({
            "type": "FeatureCollection",
            "features": features,
        }, indent=2),

        encoding="utf-8",
    )

    print("\nGeoJSON exported:", output_path)

    print(
        "\nALL NETWORK ROUTE GEOMETRY TESTS PASSED"
    )


if __name__ == "__main__":
    main()