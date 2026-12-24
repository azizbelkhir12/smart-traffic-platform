
import argparse
import json

from app.services.vision_congestion_service import (
    vision_congestion_service,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Calculate road occupancy and congestion "
            "from computer vision traffic metrics"
        )
    )

    parser.add_argument(
        "--run-id",
        required=True,
        help="Vision processing run ID",
    )

    args = parser.parse_args()

    print("Starting vision congestion calculation...")
    print(f"Vision run: {args.run_id}")

    result = vision_congestion_service.calculate(
        vision_run_id=args.run_id
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
