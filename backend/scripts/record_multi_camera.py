
import argparse
import json

from app.services.multi_camera_exporter import (
    multi_camera_exporter,
)


def main():

    parser = argparse.ArgumentParser(
        description="Record multiple SUMO cameras simultaneously"
    )

    parser.add_argument(
        "--scenario",
        required=True,
    )

    parser.add_argument(
        "--cameras",
        nargs="+",
        default=["CAM_001", "CAM_002", "CAM_003"],
    )

    parser.add_argument(
        "--duration",
        type=int,
        default=120,
    )

    parser.add_argument(
        "--warmup",
        type=int,
        default=300,
    )

    parser.add_argument(
        "--seed",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    result = multi_camera_exporter.export(
        scenario=args.scenario,
        camera_ids=args.cameras,
        duration=args.duration,
        warmup=args.warmup,
        seed=args.seed,
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
