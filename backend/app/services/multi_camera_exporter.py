
import json
import math
import hashlib
import shutil

from contextlib import ExitStack
from uuid import uuid4

import traci
import traci.constants as tc

from app.core.camera_config import TRAJECTORIES_DIR
from app.core.network_validation import validate_network

from app.services.virtual_camera_service import (
    virtual_camera_service,
)

from app.services.trajectory_exporter import (
    trajectory_exporter,
)


class MultiCameraExporter:

    def export(
        self,
        scenario,
        camera_ids,
        duration=120,
        warmup=300,
        seed=42,
    ):

        if duration <= 0 or warmup < 0 or seed < 0:
            raise ValueError("Invalid recording parameters")

        if not camera_ids or len(set(camera_ids)) != len(camera_ids):
            raise ValueError("Invalid camera selection")

        available = {
            camera.camera_id: camera
            for camera in virtual_camera_service.load_cameras()
        }

        for camera_id in camera_ids:
            if camera_id not in available:
                raise ValueError(f"Unknown camera: {camera_id}")

        cameras = [
            available[camera_id]
            for camera_id in camera_ids
        ]

        frame_rates = {camera.fps for camera in cameras}

        if len(frame_rates) != 1:
            raise ValueError("Cameras must use the same FPS")

        fps = cameras[0].fps
        expected_frames = duration * fps

        config_path, network_hash = validate_network(scenario)

        routes_file = config_path.parent / "osm.rou.xml"

        generation = json.loads(
            (
                config_path.parent / "generation_metadata.json"
            ).read_text(encoding="utf-8")
        )

        with routes_file.open("rb") as file:
            route_hash = hashlib.file_digest(
                file, "sha256"
            ).hexdigest()

        if generation["route_sha256"] != route_hash:
            raise ValueError("Route fingerprint mismatch")

        if generation["route_seed"] != seed:
            raise ValueError("Route seed mismatch")

        group_id = str(uuid4())
        states = {}
        created_dirs = []
        connection = None

        variables = [
            tc.VAR_POSITION,
            tc.VAR_ANGLE,
            tc.VAR_LENGTH,
            tc.VAR_WIDTH,
            tc.VAR_SPEED,
            tc.VAR_ROAD_ID,
            tc.VAR_LANE_ID,
            tc.VAR_TYPE,
        ]

        command = [
            "sumo",
            "-c", str(config_path),
            "--begin", "0",
            "--end", str(warmup + duration),
            "--step-length", str(1 / fps),
            "--seed", str(seed),
            "--no-step-log", "true",
            "--duration-log.disable", "true",
        ]

        try:

            with ExitStack() as stack:

                for camera in cameras:

                    run_id = str(uuid4())
                    output_dir = TRAJECTORIES_DIR / run_id

                    output_dir.mkdir(
                        parents=True,
                        exist_ok=False,
                    )

                    created_dirs.append(output_dir)

                    file = stack.enter_context(
                        (output_dir / "trajectories.jsonl").open(
                            "w", encoding="utf-8"
                        )
                    )

                    states[camera.camera_id] = {
                        "run_id": run_id,
                        "output_dir": output_dir,
                        "file": file,
                        "frames": 0,
                        "nonempty": 0,
                        "instances": 0,
                        "unique": set(),
                    }

                label = f"multi_camera_{group_id}"

                traci.start(command, label=label)
                connection = traci.getConnection(label)

                print(
                    f"Recording scenario: {scenario}",
                    flush=True,
                )

                print(
                    f"Active cameras: {', '.join(camera_ids)}",
                    flush=True,
                )

                if warmup:
                    print(
                        f"Warmup: {warmup} seconds",
                        flush=True,
                    )
                    connection.simulationStep(warmup)

                for camera in cameras:

                    radius = math.hypot(
                        camera.view_width_m / 2,
                        camera.view_height_m / 2,
                    ) + 20

                    connection.junction.subscribeContext(
                        camera.junction_id,
                        tc.CMD_GET_VEHICLE_VARIABLE,
                        radius,
                        variables,
                    )

                for frame_index in range(expected_frames):

                    connection.simulationStep()

                    simulation_time = round(
                        connection.simulation.getTime(), 3
                    )

                    for camera in cameras:

                        state = states[camera.camera_id]

                        results = (
                            connection.junction
                            .getContextSubscriptionResults(
                                camera.junction_id
                            )
                            or {}
                        )

                        vehicles = []

                        for vehicle_id, data in results.items():

                            vehicle = (
                                trajectory_exporter.extract_vehicle(
                                    connection,
                                    vehicle_id,
                                    camera,
                                    data,
                                )
                            )

                            if vehicle is not None:
                                vehicles.append(vehicle)
                                state["unique"].add(vehicle_id)

                        frame = {
                            "frame_index": frame_index,
                            "simulation_time": simulation_time,
                            "camera_id": camera.camera_id,
                            "vehicle_count": len(vehicles),
                            "vehicles": vehicles,
                        }

                        state["file"].write(
                            json.dumps(frame) + "\n"
                        )

                        state["frames"] += 1
                        state["instances"] += len(vehicles)

                        if vehicles:
                            state["nonempty"] += 1

                    if (frame_index + 1) % (fps * 30) == 0:

                        print(
                            f"Frames: {frame_index + 1}/"
                            f"{expected_frames} | "
                            + " | ".join(
                                f"{camera_id}: "
                                f"{len(state['unique'])} vehicles"
                                for camera_id, state
                                in states.items()
                            ),
                            flush=True,
                        )

            connection.close()
            connection = None

            recordings = []

            for camera in cameras:

                state = states[camera.camera_id]

                if state["frames"] != expected_frames:
                    raise ValueError("Incomplete recording")

                metadata = {
                    "run_id": state["run_id"],
                    "simulation_group_id": group_id,
                    "scenario": scenario,
                    "camera_id": camera.camera_id,
                    "camera": camera.__dict__,
                    "data_origin": "simulated",
                    "acquisition_method": "traci_ground_truth",
                    "seed": seed,
                    "route_seed": generation["route_seed"],
                    "route_sha256": route_hash,
                    "network_sha256": network_hash,
                    "visibility_policy": "body_intersection",
                    "fps": fps,
                    "step_length": 1 / fps,
                    "warmup_seconds": warmup,
                    "duration_seconds": duration,
                    "frame_count": state["frames"],
                    "nonempty_frames": state["nonempty"],
                    "total_vehicle_instances": state["instances"],
                    "unique_vehicles": len(state["unique"]),
                    "trajectory_file": "trajectories.jsonl",
                }

                (
                    state["output_dir"] / "metadata.json"
                ).write_text(
                    json.dumps(metadata, indent=4),
                    encoding="utf-8",
                )

                recordings.append(metadata)

            return {
                "simulation_group_id": group_id,
                "scenario": scenario,
                "seed": seed,
                "recordings": recordings,
            }

        except BaseException:

            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass

            for directory in created_dirs:
                shutil.rmtree(directory, ignore_errors=True)

            raise


multi_camera_exporter = MultiCameraExporter()
