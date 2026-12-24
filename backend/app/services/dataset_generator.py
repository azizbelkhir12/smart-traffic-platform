
import json
import hashlib
import shutil
from pathlib import Path
from uuid import UUID

import cv2

from app.core.camera_config import (
    SIMULATION_DIR,
    TRAJECTORIES_DIR,
)
from app.core.network_validation import validate_network
from app.services.virtual_camera_service import VirtualCamera
from app.services.synthetic_video_service import synthetic_video_service


DATASETS_DIR = SIMULATION_DIR / "datasets"


class DatasetGenerator:

    def load_recording(self, run_id):
        UUID(run_id)

        source_dir = TRAJECTORIES_DIR / run_id

        metadata = json.loads(
            (source_dir / "metadata.json").read_text(
                encoding="utf-8"
            )
        )

        if metadata["run_id"] != run_id:
            raise ValueError("Run ID mismatch")

        if metadata["visibility_policy"] != "body_intersection":
            raise ValueError("Outdated visibility policy")

        if metadata["data_origin"] != "simulated":
            raise ValueError("Expected simulated data")

        scenario = metadata["scenario"]

        _, network_hash = validate_network(scenario)

        if metadata["network_sha256"] != network_hash:
            raise ValueError("Network fingerprint mismatch")

        routes_file = (
            SIMULATION_DIR
            / "scenarios"
            / scenario
            / "osm.rou.xml"
        )

        with routes_file.open("rb") as file:
            route_hash = hashlib.file_digest(
                file, "sha256"
            ).hexdigest()

        generation_path = (
            routes_file.parent / "generation_metadata.json"
        )

        if generation_path.is_file():
            generation = json.loads(
                generation_path.read_text(encoding="utf-8")
            )

            if generation["route_sha256"] != route_hash:
                raise ValueError("Route fingerprint mismatch")

            route_seed = generation["route_seed"]

        else:
            if scenario != "heavy" or metadata["seed"] != 42:
                raise ValueError("Missing generation metadata")

            print("WARNING: Legacy training route seed assumed")
            route_seed = 42

        metadata["route_seed"] = route_seed
        metadata["route_sha256"] = route_hash

        return source_dir, metadata

    def convert_bbox(self, bbox, width, height):
        x1, y1, x2, y2 = bbox

        if not (
            0 <= x1 < x2 <= width
            and 0 <= y1 < y2 <= height
        ):
            raise ValueError(f"Invalid bounding box: {bbox}")

        x_center = (x1 + x2) / (2 * width)
        y_center = (y1 + y2) / (2 * height)

        box_width = (x2 - x1) / width
        box_height = (y2 - y1) / height

        return (
            f"0 {x_center:.8f} {y_center:.8f} "
            f"{box_width:.8f} {box_height:.8f}"
        )

    def process_recording(
        self,
        dataset_dir,
        split,
        source_dir,
        metadata,
        sample_fps,
    ):
        camera = VirtualCamera(**metadata["camera"])

        if sample_fps <= 0 or camera.fps % sample_fps != 0:
            raise ValueError("Invalid sampling frame rate")

        interval = camera.fps // sample_fps

        images_dir = dataset_dir / "images" / split
        labels_dir = dataset_dir / "labels" / split

        images_dir.mkdir(parents=True, exist_ok=True)
        labels_dir.mkdir(parents=True, exist_ok=True)

        background = synthetic_video_service.create_background(
            camera
        )

        trajectory_path = (
            source_dir / metadata["trajectory_file"]
        )

        image_count = 0
        annotation_count = 0
        empty_images = 0
        frame_count = 0

        with trajectory_path.open(
            "r", encoding="utf-8"
        ) as file:

            for line in file:
                frame = json.loads(line)
                frame_index = frame["frame_index"]

                if frame_index != frame_count:
                    raise ValueError("Unexpected frame index")

                frame_count += 1

                if frame_index % interval != 0:
                    continue

                image = background.copy()
                labels = []

                for vehicle in frame["vehicles"]:
                    annotation = (
                        synthetic_video_service.draw_vehicle(
                            image,
                            camera,
                            vehicle,
                        )
                    )

                    if annotation is None:
                        continue

                    label = self.convert_bbox(
                        annotation["bbox"],
                        camera.width,
                        camera.height,
                    )

                    labels.append(label)

                filename = (
                    f"{metadata['run_id']}_{frame_index:06d}"
                )

                image_path = images_dir / f"{filename}.jpg"
                label_path = labels_dir / f"{filename}.txt"

                success = cv2.imwrite(
                    str(image_path),
                    image,
                    [cv2.IMWRITE_JPEG_QUALITY, 95],
                )

                if not success:
                    raise RuntimeError(
                        f"Could not save {image_path}"
                    )

                label_path.write_text(
                    "\n".join(labels) + ("\n" if labels else ""),
                    encoding="utf-8",
                )

                image_count += 1
                annotation_count += len(labels)

                if not labels:
                    empty_images += 1

                if image_count % 100 == 0:
                    print(
                        f"{split}: {image_count} images",
                        flush=True,
                    )

        if frame_count != metadata["frame_count"]:
            raise ValueError("Trajectory frame count mismatch")

        expected_images = (
            frame_count + interval - 1
        ) // interval

        if image_count != expected_images:
            raise ValueError("Image count mismatch")

        if annotation_count == 0:
            raise ValueError(f"No annotations in {split}")

        return {
            "run_id": metadata["run_id"],
            "scenario": metadata["scenario"],
            "camera_id": camera.camera_id,
            "simulation_seed": metadata["seed"],
            "route_seed": metadata["route_seed"],
            "route_sha256": metadata["route_sha256"],
            "network_sha256": metadata["network_sha256"],
            "images": image_count,
            "annotations": annotation_count,
            "empty_images": empty_images,
        }

    def generate(
        self,
        name,
        train_run,
        val_run,
        test_run,
        sample_fps=2,
    ):
        if (
            not name
            or name in {".", ".."}
            or Path(name).name != name
        ):
            raise ValueError("Invalid dataset name")

        runs = {
            "train": train_run,
            "val": val_run,
            "test": test_run,
        }

        if len(set(runs.values())) != 3:
            raise ValueError("Duplicate recording across splits")

        recordings = {
            split: self.load_recording(run_id)
            for split, run_id in runs.items()
        }

        route_hashes = {
            metadata["route_sha256"]
            for _, metadata in recordings.values()
        }

        route_seeds = {
            metadata["route_seed"]
            for _, metadata in recordings.values()
        }

        network_hashes = {
            metadata["network_sha256"]
            for _, metadata in recordings.values()
        }

        if len(route_hashes) != 3:
            raise ValueError("Duplicate route files across splits")

        if len(route_seeds) != 3:
            raise ValueError("Duplicate route seeds across splits")

        if len(network_hashes) != 1:
            raise ValueError("Incompatible recording networks")

        dataset_dir = DATASETS_DIR / name

        if dataset_dir.exists():
            raise FileExistsError(
                f"Dataset '{name}' already exists"
            )

        dataset_dir.mkdir(parents=True)

        try:
            manifest = {
                "name": name,
                "data_origin": "simulated",
                "sample_fps": sample_fps,
                "classes": ["vehicle"],
                "splits": {},
            }

            for split, recording in recordings.items():
                source_dir, metadata = recording

                print(f"\nGenerating {split} dataset", flush=True)

                manifest["splits"][split] = (
                    self.process_recording(
                        dataset_dir,
                        split,
                        source_dir,
                        metadata,
                        sample_fps,
                    )
                )

            yaml_content = (
                f'path: "{dataset_dir.resolve().as_posix()}"\n'
                "train: images/train\n"
                "val: images/val\n"
                "test: images/test\n\n"
                "nc: 1\n"
                "names:\n"
                "  0: vehicle\n"
            )

            (dataset_dir / "data.yaml").write_text(
                yaml_content,
                encoding="utf-8",
            )

            manifest["total_images"] = sum(
                item["images"]
                for item in manifest["splits"].values()
            )

            manifest["total_annotations"] = sum(
                item["annotations"]
                for item in manifest["splits"].values()
            )

            (dataset_dir / "manifest.json").write_text(
                json.dumps(manifest, indent=4),
                encoding="utf-8",
            )

            return manifest

        except Exception:
            shutil.rmtree(dataset_dir, ignore_errors=True)
            raise


dataset_generator = DatasetGenerator()
