
import argparse
import json

from app.services.dataset_generator import dataset_generator


def main():
    parser = argparse.ArgumentParser(
        description="Generate a synthetic YOLO traffic dataset"
    )

    parser.add_argument("--name", default="traffic_pilot")
    parser.add_argument("--train-run", required=True)
    parser.add_argument("--val-run", required=True)
    parser.add_argument("--test-run", required=True)
    parser.add_argument("--sample-fps", type=int, default=2)

    args = parser.parse_args()

    print("Starting dataset generation...", flush=True)

    result = dataset_generator.generate(
        name=args.name,
        train_run=args.train_run,
        val_run=args.val_run,
        test_run=args.test_run,
        sample_fps=args.sample_fps,
    )

    print("\nDataset generation completed\n")
    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
