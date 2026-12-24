import argparse
import json

from app.services.segment_evaluation_service import (
    segment_evaluation_service,
)


def main():

    parser = argparse.ArgumentParser(
        description="Evaluate road association accuracy"
    )

    parser.add_argument(
        "--run-id",
        required=True,
    )

    args = parser.parse_args()

    print("Starting road association evaluation...")

    result = segment_evaluation_service.evaluate(
        args.run_id
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()