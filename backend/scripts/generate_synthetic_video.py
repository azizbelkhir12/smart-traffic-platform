
import argparse
import json

from app.services.synthetic_video_service import (
    synthetic_video_service,
)


def main():

    parser = argparse.ArgumentParser(
        description="Generate synthetic traffic video"
    )

    parser.add_argument(
        "--run-id",
        required=True,
        help="Trajectory recording run ID",
    )

    args = parser.parse_args()

    result = synthetic_video_service.generate(
        args.run_id
    )

    print("\nSynthetic video generated\n")

    print(
        json.dumps(result, indent=4)
    )


if __name__ == "__main__":
    main()
