import argparse
import json

from app.services.segment_metrics_service import (
    segment_metrics_service,
)


def main():

    parser = argparse.ArgumentParser(
        description="Calculate road segment traffic metrics"
    )

    parser.add_argument(
        "--run-id",
        required=True,
    )

    args = parser.parse_args()

    print("Calculating road segment traffic metrics...")

    result = segment_metrics_service.calculate(
        args.run_id
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()