import argparse
import json

from app.services.road_association_service import (
    road_association_service,
)


def main():

    parser = argparse.ArgumentParser(
        description="Associate vehicles with road segments"
    )

    parser.add_argument(
        "--run-id",
        required=True,
    )

    args = parser.parse_args()

    print("Starting road segment association...")
    print(f"Vision run: {args.run_id}")

    result = road_association_service.associate(
        args.run_id
    )

    print(
        json.dumps(result, indent=4)
    )


if __name__ == "__main__":
    main()