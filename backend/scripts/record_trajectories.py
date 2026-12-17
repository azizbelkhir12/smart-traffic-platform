import argparse
import json

from app.services.trajectory_exporter import (
    trajectory_exporter,
)


def main():

    parser = argparse.ArgumentParser(
        description="Record SUMO vehicle trajectories"
    )

    parser.add_argument(
        "--scenario",
        default="normal",
    )

    parser.add_argument(
        "--camera",
        default="CAM_001",
    )

    parser.add_argument(
        "--duration",
        type=int,
        default=300,
    )

    parser.add_argument(
        "--warmup",
        type=int,
        default=60,
    )

    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    metadata = trajectory_exporter.export(
        scenario=args.scenario,
        camera_id=args.camera,
        duration=args.duration,
        warmup=args.warmup,
        seed=args.seed,
    )

    print("\nRecording completed\n")

    print(json.dumps(metadata, indent=4))

    if metadata["unique_vehicles"] == 0:
        print(
            "\nWARNING: No vehicles observed. "
            "Try a longer recording or another camera."
        )


if __name__ == "__main__":
    main()
