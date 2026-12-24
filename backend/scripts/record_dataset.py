
import argparse
import json
import hashlib
from collections import defaultdict

from app.core.camera_config import (
    SIMULATION_DIR,
    TRAJECTORIES_DIR,
)

from app.core.scenario_config import (
    SCENARIO_PRESETS,
    DATASET_SEEDS,
    SCENARIO_SEED,
)

from app.core.network_validation import validate_network

from app.services.multi_camera_exporter import (
    multi_camera_exporter,
)

from app.services.virtual_camera_service import (
    virtual_camera_service,
)


CAMERA_IDS = ["CAM_001", "CAM_002", "CAM_003"]

DURATION = 120
WARMUP = 300
FPS = 10

MANIFEST_PATH = (
    SIMULATION_DIR / "dataset_recordings.json"
)


def get_variant(scenario, seed):

    return (
        scenario
        if seed == SCENARIO_SEED
        else f"{scenario}_seed{seed}"
    )


def find_existing_recordings(scenario, seed):

    config_path, network_hash = validate_network(scenario)

    routes_path = config_path.parent / "osm.rou.xml"

    with routes_path.open("rb") as file:
        route_hash = hashlib.file_digest(
            file, "sha256"
        ).hexdigest()

    cameras = {
        camera.camera_id: camera.__dict__
        for camera in virtual_camera_service.load_cameras()
    }

    groups = defaultdict(dict)

    for path in TRAJECTORIES_DIR.glob("*/metadata.json"):

        try:

            metadata = json.loads(
                path.read_text(encoding="utf-8")
            )

            camera_id = metadata.get("camera_id")

            if (
                metadata.get("scenario") != scenario
                or metadata.get("seed") != seed
                or metadata.get("route_seed") != seed
                or metadata.get("route_sha256") != route_hash
                or metadata.get("network_sha256") != network_hash
                or metadata.get("duration_seconds") != DURATION
                or metadata.get("warmup_seconds") != WARMUP
                or metadata.get("fps") != FPS
                or metadata.get("frame_count") != DURATION * FPS
                or metadata.get("visibility_policy") != "body_intersection"
                or metadata.get("data_origin") != "simulated"
                or camera_id not in CAMERA_IDS
                or metadata.get("camera") != cameras.get(camera_id)
                or metadata.get("run_id") != path.parent.name
            ):
                continue

            group_id = metadata.get("simulation_group_id")

            if not group_id:
                continue

            trajectory = path.parent / "trajectories.jsonl"

            if not trajectory.is_file():
                continue

            with trajectory.open("r", encoding="utf-8") as file:
                frame_count = sum(1 for _ in file)

            if frame_count != DURATION * FPS:
                continue

            groups[group_id][camera_id] = metadata

        except (OSError, ValueError, KeyError):
            continue

    for group_id, recordings in sorted(groups.items()):

        if set(recordings) == set(CAMERA_IDS):

            return {
                "simulation_group_id": group_id,
                "scenario": scenario,
                "seed": seed,
                "recordings": [
                    recordings[camera_id]
                    for camera_id in CAMERA_IDS
                ],
            }

    return None


def save_manifest(manifest):

    temporary_path = MANIFEST_PATH.with_suffix(".tmp")

    temporary_path.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    temporary_path.replace(MANIFEST_PATH)


def main():

    parser = argparse.ArgumentParser(
        description="Automated multi-camera dataset recording"
    )

    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=list(SCENARIO_PRESETS),
        default=list(SCENARIO_PRESETS),
    )

    parser.add_argument(
        "--splits",
        nargs="+",
        choices=list(DATASET_SEEDS),
        default=list(DATASET_SEEDS),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    tasks = [
        (split, get_variant(scenario, seed), seed)
        for split in dict.fromkeys(args.splits)
        for seed in DATASET_SEEDS[split]
        for scenario in dict.fromkeys(args.scenarios)
    ]

    manifest = {
        "data_origin": "simulated",
        "duration_seconds": DURATION,
        "warmup_seconds": WARMUP,
        "fps": FPS,
        "cameras": CAMERA_IDS,
        "expected_simulations": len(tasks),
        "expected_recordings": len(tasks) * len(CAMERA_IDS),
        "splits": {
            "train": [],
            "val": [],
            "test": [],
        },
        "generated": 0,
        "reused": 0,
        "failed": [],
        "complete": False,
    }

    print(f"Total simulations: {len(tasks)}")
    print(f"Total recordings: {len(tasks) * len(CAMERA_IDS)}")

    for index, (split, scenario, seed) in enumerate(tasks, 1):

        print(
            f"\n[{index}/{len(tasks)}] "
            f"{scenario} | {split} | seed={seed}",
            flush=True,
        )

        if args.dry_run:
            continue

        try:

            result = find_existing_recordings(
                scenario,
                seed,
            )

            if result is not None:

                print("Existing complete recordings reused")

                manifest["reused"] += 1

            else:

                result = multi_camera_exporter.export(
                    scenario=scenario,
                    camera_ids=CAMERA_IDS,
                    duration=DURATION,
                    warmup=WARMUP,
                    seed=seed,
                )

                manifest["generated"] += 1

            for recording in result["recordings"]:

                manifest["splits"][split].append({
                    "run_id": recording["run_id"],
                    "simulation_group_id": (
                        recording["simulation_group_id"]
                    ),
                    "scenario": recording["scenario"],
                    "camera_id": recording["camera_id"],
                    "seed": recording["seed"],
                    "route_sha256": recording["route_sha256"],
                    "network_sha256": recording["network_sha256"],
                    "frame_count": recording["frame_count"],
                    "nonempty_frames": recording["nonempty_frames"],
                    "vehicle_instances": (
                        recording["total_vehicle_instances"]
                    ),
                    "unique_vehicles": recording["unique_vehicles"],
                })

            print("Recording group completed", flush=True)

        except Exception as error:

            manifest["failed"].append({
                "scenario": scenario,
                "split": split,
                "seed": seed,
                "error": str(error),
            })

            print(f"ERROR: {error}", flush=True)

        save_manifest(manifest)

    if args.dry_run:

        print("\nDry run completed. No recordings created.")
        return

    manifest["total_recordings"] = sum(
        len(recordings)
        for recordings in manifest["splits"].values()
    )

    manifest["total_frames"] = sum(
        recording["frame_count"]
        for recordings in manifest["splits"].values()
        for recording in recordings
    )

    manifest["total_vehicle_instances"] = sum(
        recording["vehicle_instances"]
        for recordings in manifest["splits"].values()
        for recording in recordings
    )

    manifest["complete"] = (
        not manifest["failed"]
        and manifest["total_recordings"]
        == manifest["expected_recordings"]
    )

    save_manifest(manifest)

    print("\nRecording summary")

    print(json.dumps({
        "generated_simulations": manifest["generated"],
        "reused_simulations": manifest["reused"],
        "failed_simulations": len(manifest["failed"]),
        "train_recordings": len(manifest["splits"]["train"]),
        "val_recordings": len(manifest["splits"]["val"]),
        "test_recordings": len(manifest["splits"]["test"]),
        "total_recordings": manifest["total_recordings"],
        "total_frames": manifest["total_frames"],
        "total_vehicle_instances": (
            manifest["total_vehicle_instances"]
        ),
        "complete": manifest["complete"],
        "manifest": str(MANIFEST_PATH),
    }, indent=4))

    if not manifest["complete"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
