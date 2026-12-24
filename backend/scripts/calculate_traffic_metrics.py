
import argparse
import json

from app.services.traffic_metrics_service import (
    traffic_metrics_service,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Calculate traffic metrics "
            "from computer vision tracking results"
        )
    )

    parser.add_argument(
        "--run-id",
        required=True,
        help="Vision processing run ID",
    )

    args = parser.parse_args()

    print("Starting traffic metrics calculation...")
    print(f"Vision run: {args.run_id}")

    result = traffic_metrics_service.calculate(
        vision_run_id=args.run_id,
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
