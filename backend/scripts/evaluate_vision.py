
import argparse
import json

from app.services.evaluation_service import (
    evaluation_service,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate computer vision traffic measurements "
            "against SUMO ground truth"
        )
    )

    parser.add_argument(
        "--run-id",
        required=True,
        help="Vision processing run ID",
    )

    args = parser.parse_args()

    print("Starting scientific evaluation...")
    print(f"Vision run: {args.run_id}")

    result = evaluation_service.evaluate(
        vision_run_id=args.run_id,
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
