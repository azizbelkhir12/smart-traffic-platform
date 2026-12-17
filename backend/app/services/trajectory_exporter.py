import json
import math
from pathlib import Path
from uuid import uuid4

import traci
import cv2
import numpy as np
from app.core.network_validation import validate_network
import traci.constants as tc

from app.core.camera_config import (
    SIMULATION_DIR,
    TRAJECTORIES_DIR,
    RECORDING_SEED,
)

from app.services.virtual_camera_service import (
    VirtualCamera,
    virtual_camera_service,
)


class TrajectoryExporter:

    def extract_vehicle(
        self,
        connection,
        vehicle_id: str,
        camera: VirtualCamera,
        data: dict,
    ):

        x, y = data[tc.VAR_POSITION]

        angle = data[tc.VAR_ANGLE]
        length = data[tc.VAR_LENGTH]
        width = data[tc.VAR_WIDTH]

        # SUMO position refers to the front of the vehicle.
        # Convert it to the vehicle's geometric center.
        radians = math.radians(angle)

        center_x = x - math.sin(radians) * length / 2
        center_y = y - math.cos(radians) * length / 2

        # Test the actual oriented body against the camera rectangle.
        forward = np.array([math.sin(radians), math.cos(radians)])
        right = np.array([math.cos(radians), -math.sin(radians)])
        center = np.array([center_x - camera.x, center_y - camera.y])
        body = np.array([center + a * forward * length / 2 + b * right * width / 2
                         for a, b in [(1, 1), (1, -1), (-1, -1), (-1, 1)]], dtype=np.float32)
        w, h = camera.view_width_m / 2, camera.view_height_m / 2
        view = np.array([[-w, -h], [w, -h], [w, h], [-w, h]], dtype=np.float32)
        area, _ = cv2.intersectConvexConvex(body, view)
        if area <= 0:
            return None

        pixel_x, pixel_y = camera.world_to_pixel(
            center_x,
            center_y,
        )

        return {
            "vehicle_id": vehicle_id,
            "vehicle_type": data[tc.VAR_TYPE],
            "x": round(center_x, 3),
            "y": round(center_y, 3),
            "pixel_x": pixel_x,
            "pixel_y": pixel_y,
            "angle": round(angle, 2),
            "length": length,
            "width": width,
            "speed_kmh": round(
                data[tc.VAR_SPEED] * 3.6, 2
            ),
            "edge_id": data[tc.VAR_ROAD_ID],
            "lane_id": data[tc.VAR_LANE_ID],
        }

    def export(
        self,
        scenario: str = "normal",
        camera_id: str = "CAM_001",
        duration: int = 300,
        warmup: int = 60,
        seed: int = RECORDING_SEED,
    ):

        if duration <= 0 or warmup < 0:
            raise ValueError("Invalid recording duration")

        if Path(scenario).name != scenario:
            raise ValueError("Invalid scenario name")

        cameras = virtual_camera_service.load_cameras()

        camera = next(
            (
                item for item in cameras
                if item.camera_id == camera_id
            ),
            None,
        )

        if camera is None:
            raise ValueError(
                f"Camera not found: {camera_id}"
            )

        config_path, network_sha256 = validate_network(scenario)
        if seed < 0:
            raise ValueError("Invalid seed")

        run_id = str(uuid4())

        output_dir = TRAJECTORIES_DIR / run_id
        output_dir.mkdir(parents=True, exist_ok=False)

        output_path = output_dir / "trajectories.jsonl"

        step_length = 1.0 / camera.fps

        command = [
            "sumo",
            "-c", str(config_path),
            "--begin", "0",
            "--end", str(warmup + duration),
            "--step-length", str(step_length),
            "--seed", str(seed),
            "--no-step-log", "true",
            "--duration-log.disable", "true",
        ]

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

        frame_count = 0
        nonempty_frames = 0
        total_detections = 0
        unique_vehicles = set()

        label = f"recording_{run_id}"

        traci.start(command, label=label)
        connection = traci.getConnection(label)

        try:
            # Allow traffic to populate the network.
            if warmup:
                connection.simulationStep(warmup)

            # Subscribe to vehicles near the camera.
            # The radius covers the rectangular camera view.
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

            expected_frames = duration * camera.fps

            with output_path.open(
                "w", encoding="utf-8"
            ) as file:

                for frame_index in range(expected_frames):

                    connection.simulationStep()

                    simulation_time = (
                        connection.simulation.getTime()
                    )

                    results = (
                        connection.junction
                        .getContextSubscriptionResults(
                            camera.junction_id
                        )
                        or {}
                    )

                    vehicles = []

                    for vehicle_id, data in results.items():

                        vehicle = self.extract_vehicle(
                            connection,
                            vehicle_id,
                            camera,
                            data,
                        )

                        if vehicle is not None:
                            vehicles.append(vehicle)
                            unique_vehicles.add(vehicle_id)

                    frame = {
                        "frame_index": frame_index,
                        "simulation_time": round(
                            simulation_time, 3
                        ),
                        "camera_id": camera_id,
                        "vehicle_count": len(vehicles),
                        "vehicles": vehicles,
                    }

                    file.write(json.dumps(frame) + "\n")

                    frame_count += 1
                    total_detections += len(vehicles)

                    if vehicles:
                        nonempty_frames += 1

                    if frame_count % (camera.fps * 30) == 0:
                        print(
                            f"Frames: {frame_count}/"
                            f"{expected_frames} | "
                            f"Unique vehicles: "
                            f"{len(unique_vehicles)}"
                        )

        finally:
            connection.close()

        metadata = {
            "run_id": run_id,
            "scenario": scenario,
            "camera_id": camera_id,
            "camera": camera.__dict__,
            "data_origin": "simulated",
            "acquisition_method": "traci_ground_truth",
            "seed": seed,
            "network_sha256": network_sha256,
            "visibility_policy": "body_intersection",
            "fps": camera.fps,
            "step_length": step_length,
            "warmup_seconds": warmup,
            "duration_seconds": duration,
            "frame_count": frame_count,
            "nonempty_frames": nonempty_frames,
            "total_vehicle_instances": total_detections,
            "unique_vehicles": len(unique_vehicles),
            "trajectory_file": output_path.name,
        }

        with (output_dir / "metadata.json").open(
            "w", encoding="utf-8"
        ) as file:
            json.dump(metadata, file, indent=4)

        return metadata


trajectory_exporter = TrajectoryExporter()
