
import argparse
import json
import math
import random
from pathlib import Path

import cv2

from app.core.camera_config import SIMULATION_DIR


def validate_dataset(name, samples=6):

    dataset_dir = SIMULATION_DIR / "datasets" / name

    manifest = json.loads(
        (dataset_dir / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    preview_dir = dataset_dir / "previews"
    preview_dir.mkdir(exist_ok=True)

    rng = random.Random(42)
    results = {}

    for split in ("train", "val", "test"):

        images_dir = dataset_dir / "images" / split
        labels_dir = dataset_dir / "labels" / split

        images = sorted(images_dir.glob("*.jpg"))
        labels = sorted(labels_dir.glob("*.txt"))

        if not images:
            raise ValueError(f"No images in {split}")

        if {p.stem for p in images} != {p.stem for p in labels}:
            raise ValueError(f"Image/label mismatch in {split}")

        selected = set(
            rng.sample(images, min(samples, len(images)))
        )

        annotations = 0
        empty_images = 0

        for image_path in images:

            image = cv2.imread(str(image_path))

            if image is None:
                raise ValueError(f"Invalid image: {image_path}")

            height, width = image.shape[:2]

            label_path = labels_dir / f"{image_path.stem}.txt"

            lines = label_path.read_text(
                encoding="utf-8"
            ).splitlines()

            if not lines:
                empty_images += 1

            for line in lines:

                values = line.split()

                if len(values) != 5:
                    raise ValueError(f"Invalid label: {label_path}")

                class_id = int(values[0])
                x, y, w, h = map(float, values[1:])

                if class_id != 0:
                    raise ValueError("Unexpected class ID")

                if not all(
                    math.isfinite(v) for v in (x, y, w, h)
                ):
                    raise ValueError("Non-finite coordinates")

                if not (
                    0 <= x <= 1
                    and 0 <= y <= 1
                    and 0 < w <= 1
                    and 0 < h <= 1
                ):
                    raise ValueError("Invalid normalized coordinates")

                epsilon = 1e-6

                if (
                    x - w / 2 < -epsilon
                    or y - h / 2 < -epsilon
                    or x + w / 2 > 1 + epsilon
                    or y + h / 2 > 1 + epsilon
                ):
                    raise ValueError("Bounding box outside image")

                annotations += 1

                if image_path in selected:

                    x1 = max(0, round((x - w / 2) * width))
                    y1 = max(0, round((y - h / 2) * height))
                    x2 = min(width - 1, round((x + w / 2) * width))
                    y2 = min(height - 1, round((y + h / 2) * height))

                    cv2.rectangle(
                        image,
                        (x1, y1),
                        (x2, y2),
                        (0, 255, 0),
                        2,
                    )

                    cv2.putText(
                        image,
                        "vehicle",
                        (x1, max(15, y1 - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.4,
                        (0, 255, 0),
                        1,
                    )

            if image_path in selected:

                output_path = (
                    preview_dir / f"{split}_{image_path.name}"
                )

                if not cv2.imwrite(str(output_path), image):
                    raise RuntimeError("Preview saving failed")

        result = {
            "images": len(images),
            "labels": len(labels),
            "annotations": annotations,
            "empty_images": empty_images,
            "previews": len(selected),
            "status": "PASS",
        }

        expected = manifest["splits"][split]

        for key in ("images", "annotations", "empty_images"):
            if result[key] != expected[key]:
                raise ValueError(
                    f"Manifest mismatch: {split}/{key}"
                )

        results[split] = result

        print(f"{split}: PASS")

    report = {
        "dataset": name,
        "status": "PASS",
        "splits": results,
    }

    (dataset_dir / "validation_report.json").write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print(json.dumps(report, indent=4))
    print(f"\nPreviews saved to: {preview_dir}")


def main():

    parser = argparse.ArgumentParser(
        description="Validate YOLO dataset and generate previews"
    )

    parser.add_argument("--name", default="traffic_pilot")
    parser.add_argument("--samples", type=int, default=6)

    args = parser.parse_args()

    validate_dataset(args.name, args.samples)


if __name__ == "__main__":
    main()
