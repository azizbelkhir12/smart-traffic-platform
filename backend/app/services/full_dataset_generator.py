
import json
import hashlib
import shutil

import cv2

from app.core.camera_config import (
    SIMULATION_DIR,
    TRAJECTORIES_DIR,
)

from app.core.scenario_config import (
    DATASET_SEEDS,
    SCENARIO_PRESETS,
    SCENARIO_SEED,
)

from app.core.network_validation import validate_network

from app.services.virtual_camera_service import VirtualCamera

from app.services.synthetic_video_service import (
    synthetic_video_service,
)

from app.services.dataset_generator import dataset_generator


class FullDatasetGenerator:

    def __init__(self):
        self.backgrounds = {}

    def load_manifest(self):

        path = SIMULATION_DIR / "dataset_recordings.json"

        manifest = json.loads(
            path.read_text(encoding="utf-8")
        )

        if not manifest.get("complete"):
            raise ValueError("Recording batch is incomplete")

        if manifest.get("failed"):
            raise ValueError("Recording batch contains failures")

        expected = {
            "train": 75,
            "val": 15,
            "test": 15,
        }

        run_ids = set()
        route_splits = {}
        group_splits = {}
        network_hashes = set()

        for split, count in expected.items():

            recordings = manifest["splits"][split]

            if len(recordings) != count:
                raise ValueError(
                    f"Invalid recording count for {split}"
                )

            combinations = set()

            for recording in recordings:

                run_id = recording["run_id"]
                seed = recording["seed"]
                route_hash = recording["route_sha256"]
                group_id = recording["simulation_group_id"]

                if run_id in run_ids:
                    raise ValueError("Duplicate recording")

                run_ids.add(run_id)

                if seed not in DATASET_SEEDS[split]:
                    raise ValueError("Invalid split seed")

                if route_splits.setdefault(
                    route_hash, split
                ) != split:
                    raise ValueError("Route leakage detected")

                if group_splits.setdefault(
                    group_id, split
                ) != split:
                    raise ValueError("Simulation leakage detected")

                network_hashes.add(
                    recording["network_sha256"]
                )

                combination = (
                    recording["scenario"],
                    recording["camera_id"],
                    seed,
                )

                if combination in combinations:
                    raise ValueError("Duplicate combination")

                combinations.add(combination)

            expected_combinations = {
                (
                    scenario
                    if seed == SCENARIO_SEED
                    else f"{scenario}_seed{seed}",
                    camera_id,
                    seed,
                )
                for scenario in SCENARIO_PRESETS
                for seed in DATASET_SEEDS[split]
                for camera_id in [
                    "CAM_001", "CAM_002", "CAM_003"
                ]
            }

            if combinations != expected_combinations:
                raise ValueError("Missing scenario-camera combinations")

        if len(network_hashes) != 1:
            raise ValueError("Inconsistent road networks")

        return manifest

    def get_background(self, camera):

        key = json.dumps(
            camera.__dict__,
            sort_keys=True,
        )

        if key not in self.backgrounds:

            self.backgrounds[key] = (
                synthetic_video_service.create_background(
                    camera
                )
            )

        return self.backgrounds[key]

    def load_recording(self, recording):

        run_id = recording["run_id"]

        source_dir, metadata = (
            dataset_generator.load_recording(run_id)
        )

        for key in [
            "run_id",
            "scenario",
            "camera_id",
            "seed",
            "simulation_group_id",
            "route_sha256",
            "network_sha256",
            "frame_count",
        ]:

            if metadata.get(key) != recording.get(key):
                raise ValueError(
                    f"Metadata mismatch: {run_id}, {key}"
                )

        config_path, network_hash = validate_network(
            metadata["scenario"]
        )

        routes_path = config_path.parent / "osm.rou.xml"

        with routes_path.open("rb") as file:

            route_hash = hashlib.file_digest(
                file, "sha256"
            ).hexdigest()

        if route_hash != recording["route_sha256"]:
            raise ValueError("Route fingerprint mismatch")

        if network_hash != recording["network_sha256"]:
            raise ValueError("Network fingerprint mismatch")

        return source_dir, metadata

    def process_recording(
        self,
        dataset_dir,
        split,
        recording,
        sample_fps,
    ):

        source_dir, metadata = self.load_recording(
            recording
        )

        camera = VirtualCamera(**metadata["camera"])

        if sample_fps <= 0 or camera.fps % sample_fps:
            raise ValueError("Invalid sampling FPS")

        interval = camera.fps // sample_fps

        images_dir = dataset_dir / "images" / split
        labels_dir = dataset_dir / "labels" / split

        background = self.get_background(camera)

        image_count = 0
        annotation_count = 0
        empty_images = 0
        frame_count = 0

        trajectory_path = (
            source_dir / "trajectories.jsonl"
        )

        with trajectory_path.open(
            "r", encoding="utf-8"
        ) as file:

            for line in file:

                frame = json.loads(line)

                if frame["frame_index"] != frame_count:
                    raise ValueError("Invalid frame sequence")

                if frame["camera_id"] != camera.camera_id:
                    raise ValueError("Camera mismatch")

                if frame["vehicle_count"] != len(
                    frame["vehicles"]
                ):
                    raise ValueError("Vehicle count mismatch")

                frame_count += 1

                if frame["frame_index"] % interval != 0:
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

                    label = dataset_generator.convert_bbox(
                        annotation["bbox"],
                        camera.width,
                        camera.height,
                    )

                    labels.append(label)

                filename = (
                    f"{metadata['run_id']}_"
                    f"{frame['frame_index']:06d}"
                )

                image_path = images_dir / f"{filename}.jpg"
                label_path = labels_dir / f"{filename}.txt"

                success = cv2.imwrite(
                    str(image_path),
                    image,
                    [cv2.IMWRITE_JPEG_QUALITY, 95],
                )

                if not success:
                    raise IOError(
                        f"Cannot write image: {image_path}"
                    )

                label_path.write_text(
                    "\n".join(labels),
                    encoding="utf-8",
                )

                image_count += 1
                annotation_count += len(labels)

                if not labels:
                    empty_images += 1

        if frame_count != metadata["frame_count"]:
            raise ValueError("Incomplete trajectory")

        expected_images = (
            frame_count + interval - 1
        ) // interval

        if image_count != expected_images:
            raise ValueError("Incorrect image count")

        return {
            "run_id": metadata["run_id"],
            "simulation_group_id": metadata[
                "simulation_group_id"
            ],
            "scenario": metadata["scenario"],
            "camera_id": camera.camera_id,
            "seed": metadata["seed"],
            "route_sha256": metadata["route_sha256"],
            "network_sha256": metadata["network_sha256"],
            "images": image_count,
            "annotations": annotation_count,
            "empty_images": empty_images,
        }

    def generate(
        self,
        name="traffic_full",
        sample_fps=2,
    ):

        if not name or not all(
            char.isalnum() or char in "_-"
            for char in name
        ):
            raise ValueError("Invalid dataset name")

        source_manifest = self.load_manifest()

        dataset_dir = (
            SIMULATION_DIR / "datasets" / name
        )

        if dataset_dir.exists():
            raise FileExistsError(
                f"Dataset already exists: {dataset_dir}"
            )

        self.backgrounds.clear()

        manifest = {
            "name": name,
            "data_origin": "simulated",
            "sample_fps": sample_fps,
            "classes": {"0": "vehicle"},
            "splits": {},
        }

        try:

            dataset_dir.mkdir(
                parents=True,
                exist_ok=False,
            )

            for split in ["train", "val", "test"]:

                (dataset_dir / "images" / split).mkdir(
                    parents=True
                )

                (dataset_dir / "labels" / split).mkdir(
                    parents=True
                )

                recordings = source_manifest["splits"][split]

                statistics = {
                    "images": 0,
                    "annotations": 0,
                    "empty_images": 0,
                    "recordings": [],
                }

                for index, recording in enumerate(
                    recordings, 1
                ):

                    print(
                        f"[{split} {index}/{len(recordings)}] "
                        f"{recording['scenario']} | "
                        f"{recording['camera_id']}",
                        flush=True,
                    )

                    result = self.process_recording(
                        dataset_dir,
                        split,
                        recording,
                        sample_fps,
                    )

                    statistics["recordings"].append(result)

                    for key in [
                        "images",
                        "annotations",
                        "empty_images",
                    ]:
                        statistics[key] += result[key]

                if statistics["annotations"] == 0:
                    raise ValueError(
                        f"No vehicles in {split} partition"
                    )

                manifest["splits"][split] = statistics

                print(
                    f"{split}: "
                    f"{statistics['images']} images, "
                    f"{statistics['annotations']} annotations",
                    flush=True,
                )

            manifest["total_images"] = sum(
                item["images"]
                for item in manifest["splits"].values()
            )

            manifest["total_annotations"] = sum(
                item["annotations"]
                for item in manifest["splits"].values()
            )

            manifest["total_empty_images"] = sum(
                item["empty_images"]
                for item in manifest["splits"].values()
            )

            manifest["complete"] = True

            yaml_content = (
                f"path: '{dataset_dir.resolve().as_posix()}'\n"
                "train: images/train\n"
                "val: images/val\n"
                "test: images/test\n"
                "nc: 1\n"
                "names:\n"
                "  0: vehicle\n"
            )

            (dataset_dir / "data.yaml").write_text(
                yaml_content,
                encoding="utf-8",
            )

            (dataset_dir / "manifest.json").write_text(
                json.dumps(manifest, indent=4),
                encoding="utf-8",
            )

            return manifest

        except BaseException:

            shutil.rmtree(
                dataset_dir,
                ignore_errors=True,
            )

            raise

        finally:

            self.backgrounds.clear()


full_dataset_generator = FullDatasetGenerator()
