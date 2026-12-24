import json

from sqlalchemy import text

from app.core.database import SessionLocal

from app.services.camera_coverage_service import (
    camera_coverage_service,
)


def main():

    camera_ids = [
        "CAM_001",
        "CAM_002",
        "CAM_003",
    ]

    with SessionLocal() as db:

        for camera_id in camera_ids:

            geometry = (
                camera_coverage_service
                .get_coverage(camera_id)
            )

            statement = text("""
                WITH coverage AS (
                    SELECT ST_SetSRID(
                        ST_GeomFromGeoJSON(:geometry),
                        4326
                    ) AS geom
                )
                SELECT
                    ST_IsValid(geom) AS valid,
                    ST_Area(
                        ST_Transform(geom, 32632)
                    ) AS area_m2
                FROM coverage
            """)

            result = db.execute(
                statement,
                {
                    "geometry": json.dumps(geometry)
                },
            ).mappings().one()

            print(f"\nCamera: {camera_id}")
            print(f"Valid: {result['valid']}")
            print(
                f"Area: {result['area_m2']:.2f} m2"
            )

            assert result["valid"]

            assert abs(
                result["area_m2"] - 8100
            ) < 81

        print("\nALL CAMERA COVERAGE TESTS PASSED")


if __name__ == "__main__":
    main()