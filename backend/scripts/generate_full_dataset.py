
import argparse
import json

from app.services.full_dataset_generator import (
    full_dataset_generator,
)


def main():

    parser = argparse.ArgumentParser(
        description="Generate full YOLO traffic dataset"
    )

    parser.add_argument(
        "--name",
        default="traffic_full",
    )

    parser.add_argument(
        "--sample-fps",
        type=int,
        default=2,
    )

    args = parser.parse_args()

    result = full_dataset_generator.generate(
        name=args.name,
        sample_fps=args.sample_fps,
    )

    summary = {
        "name": result["name"],
        "total_images": result["total_images"],
        "total_annotations": result["total_annotations"],
        "total_empty_images": result["total_empty_images"],
        "complete": result["complete"],
        "splits": {},
    }

    for split, statistics in result["splits"].items():

        summary["splits"][split] = {
            "recordings": len(statistics["recordings"]),
            "images": statistics["images"],
            "annotations": statistics["annotations"],
            "empty_images": statistics["empty_images"],
        }

    print("\nDataset generation summary")
    print(json.dumps(summary, indent=4))


if __name__ == "__main__":
    main()
