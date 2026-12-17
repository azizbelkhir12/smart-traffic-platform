import json
import math
import hashlib
from pathlib import Path

import cv2
import numpy as np
import sumolib
from app.core.network_validation import validate_network

from app.core.camera_config import (
    NETWORK_PATH,
    TRAJECTORIES_DIR,
    RECORDINGS_DIR,
    GROUND_TRUTH_DIR,
)

from app.services.virtual_camera_service import VirtualCamera


class SyntheticVideoService:

    BACKGROUND_COLOR = (155, 175, 150)
    ROAD_COLOR = (65, 65, 65)
    ROAD_BORDER_COLOR = (175, 175, 175)

    VEHICLE_COLORS = [
        (220, 220, 220),
        (65, 65, 190),
        (190, 110, 45),
        (45, 180, 210),
        (45, 45, 45),
        (150, 150, 150),
    ]

    def meters_to_pixels(self, camera, meters):

        return max(
            1,
            round(
                meters * camera.width
                / camera.view_width_m
            ),
        )

    def shape_to_pixels(self, camera, shape):

        return np.array(
            [
                camera.world_to_pixel(x, y)
                for x, y in shape
            ],
            dtype=np.int32,
        )

    def shape_is_near_camera(self, camera, shape):

        if not shape:
            return False

        xs = [point[0] for point in shape]
        ys = [point[1] for point in shape]

        margin = 20

        return not (
            max(xs) < camera.x - camera.view_width_m / 2 - margin
            or
            min(xs) > camera.x + camera.view_width_m / 2 + margin
            or
            max(ys) < camera.y - camera.view_height_m / 2 - margin
            or
            min(ys) > camera.y + camera.view_height_m / 2 + margin
        )

    def create_background(self, camera):

        image = np.full(
            (camera.height, camera.width, 3),
            self.BACKGROUND_COLOR,
            dtype=np.uint8,
        )

        network = sumolib.net.readNet(
            str(NETWORK_PATH),
            withInternal=True,
        )

        lanes = []

        for edge in network.getEdges(withInternal=True):

            for lane in edge.getLanes():

                shape = lane.getShape()

                if len(shape) < 2:
                    continue

                if not self.shape_is_near_camera(
                    camera, shape
                ):
                    continue

                points = self.shape_to_pixels(
                    camera, shape
                )

                thickness = self.meters_to_pixels(
                    camera,
                    lane.getWidth(),
                )

                lanes.append((points, thickness))

        # Draw road borders.

        for points, thickness in lanes:

            cv2.polylines(
                image,
                [points],
                False,
                self.ROAD_BORDER_COLOR,
                thickness + 4,
                cv2.LINE_AA,
            )

        # Draw junction surfaces.

        for node in network.getNodes():

            shape = node.getShape()

            if len(shape) < 3:
                continue

            if not self.shape_is_near_camera(
                camera, shape
            ):
                continue

            points = self.shape_to_pixels(
                camera, shape
            )

            cv2.fillPoly(
                image,
                [points],
                self.ROAD_COLOR,
            )

        # Draw road surfaces.

        for points, thickness in lanes:

            cv2.polylines(
                image,
                [points],
                False,
                self.ROAD_COLOR,
                thickness,
                cv2.LINE_AA,
            )

        return image

    def get_vehicle_color(self, vehicle_id, appearance_seed=42):

        digest = hashlib.sha256(
            f"{appearance_seed}:{vehicle_id}".encode("utf-8")
        ).digest()

        index = digest[0] % len(
            self.VEHICLE_COLORS
        )

        return self.VEHICLE_COLORS[index]

    def vehicle_polygon(
        self,
        camera,
        vehicle,
        longitudinal_min,
        longitudinal_max,
        width_factor=1.0,
    ):

        x = vehicle["x"]
        y = vehicle["y"]

        angle = math.radians(vehicle["angle"])

        length = vehicle["length"]
        width = vehicle["width"] * width_factor

        forward = np.array([
            math.sin(angle),
            math.cos(angle),
        ])

        right = np.array([
            math.cos(angle),
            -math.sin(angle),
        ])

        center = np.array([x, y])

        corners = [
            center
            + forward * longitudinal_max * length
            - right * width / 2,

            center
            + forward * longitudinal_max * length
            + right * width / 2,

            center
            + forward * longitudinal_min * length
            + right * width / 2,

            center
            + forward * longitudinal_min * length
            - right * width / 2,
        ]

        return self.shape_to_pixels(
            camera, corners
        )

    def draw_vehicle(self, image, camera, vehicle, appearance_seed=42):

        body = self.vehicle_polygon(
            camera,
            vehicle,
            -0.5,
            0.5,
        )

        view = np.array([[0, 0], [camera.width, 0],
                         [camera.width, camera.height], [0, camera.height]], dtype=np.float32)
        area, visible = cv2.intersectConvexConvex(body.astype(np.float32), view)
        if area <= 0 or visible is None:
            return None
        visible = visible.reshape(-1, 2)

        color = self.get_vehicle_color(
            vehicle["vehicle_id"], appearance_seed
        )

        shadow = body + np.array(
            [3, 3], dtype=np.int32
        )

        cv2.fillConvexPoly(
            image, shadow, (35, 35, 35)
        )

        cv2.fillConvexPoly(
            image, body, color, cv2.LINE_AA
        )

        cv2.polylines(
            image,
            [body],
            True,
            (25, 25, 25),
            1,
            cv2.LINE_AA,
        )

        # Front windshield.

        windshield = self.vehicle_polygon(
            camera,
            vehicle,
            0.12,
            0.30,
            0.75,
        )

        cv2.fillConvexPoly(
            image,
            windshield,
            (55, 45, 35),
            cv2.LINE_AA,
        )

        # Rear windshield.

        rear_window = self.vehicle_polygon(
            camera,
            vehicle,
            -0.32,
            -0.17,
            0.75,
        )

        cv2.fillConvexPoly(
            image,
            rear_window,
            (55, 45, 35),
            cv2.LINE_AA,
        )

        # Bounding box clipped to image boundaries.

        x_min = max(0, math.floor(visible[:, 0].min()))
        y_min = max(0, math.floor(visible[:, 1].min()))

        x_max = min(
            camera.width,
            math.ceil(visible[:, 0].max()),
        )

        y_max = min(
            camera.height,
            math.ceil(visible[:, 1].max()),
        )

        if x_max <= x_min or y_max <= y_min:
            return None

        return {
            "vehicle_id": vehicle["vehicle_id"],
            "class_id": 0,
            "class_name": "vehicle",
            "bbox": [
                x_min,
                y_min,
                x_max,
                y_max,
            ],
            "speed_kmh": vehicle["speed_kmh"],
            "edge_id": vehicle["edge_id"],
            "lane_id": vehicle["lane_id"],
        }

    def generate(self, run_id: str):

        if Path(run_id).name != run_id:
            raise ValueError("Invalid run ID")

        source_dir = TRAJECTORIES_DIR / run_id

        with (source_dir / "metadata.json").open(
            "r", encoding="utf-8"
        ) as file:
            metadata = json.load(file)

        _, network_sha256 = validate_network(metadata["scenario"])
        recorded_hash = metadata.get("network_sha256")
        if recorded_hash is not None and recorded_hash != network_sha256:
            raise ValueError("Network changed since trajectory recording")
        if recorded_hash is None:
            print("WARNING: Legacy recording; original network fingerprint unavailable")

        camera = VirtualCamera(**metadata["camera"])

        trajectory_path = (
            source_dir / metadata["trajectory_file"]
        )

        recording_dir = RECORDINGS_DIR / run_id
        ground_truth_dir = GROUND_TRUTH_DIR / run_id

        recording_dir.mkdir(
            parents=True, exist_ok=True
        )

        ground_truth_dir.mkdir(
            parents=True, exist_ok=True
        )

        (recording_dir / "metadata.json").unlink(missing_ok=True)
        video_path = recording_dir / "traffic.mp4"

        annotations_path = (
            ground_truth_dir / "annotations.jsonl"
        )

        background = self.create_background(camera)

        cv2.imwrite(
            str(recording_dir / "background.png"),
            background,
        )

        writer = cv2.VideoWriter(
            str(video_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            camera.fps,
            (camera.width, camera.height),
        )

        if not writer.isOpened():
            raise RuntimeError(
                "Could not initialize video writer"
            )

        frame_count = 0
        annotation_count = 0

        try:

            with trajectory_path.open(
                "r", encoding="utf-8"
            ) as source, annotations_path.open(
                "w", encoding="utf-8"
            ) as target:

                for line in source:

                    frame_data = json.loads(line)

                    if frame_data["frame_index"] != frame_count:
                        raise ValueError(
                            "Unexpected frame index"
                        )

                    image = background.copy()

                    annotations = []

                    for vehicle in frame_data["vehicles"]:

                        annotation = self.draw_vehicle(
                            image,
                            camera,
                            vehicle,
                            metadata.get("seed", 42),
                        )

                        if annotation is not None:
                            annotations.append(annotation)

                    writer.write(image)

                    target.write(
                        json.dumps({
                            "frame_index": frame_data["frame_index"],
                            "simulation_time": frame_data["simulation_time"],
                            "camera_id": camera.camera_id,
                            "vehicle_count": len(annotations),
                            "annotations": annotations,
                        }) + "\n"
                    )

                    frame_count += 1
                    annotation_count += len(annotations)

                    if frame_count % 300 == 0:

                        print(
                            f"Rendered: {frame_count}/"
                            f"{metadata['frame_count']} frames"
                        )

        finally:
            writer.release()

        if frame_count != metadata["frame_count"]:
            raise RuntimeError(
                "Rendered frame count does not match recording"
            )

        result = {
            "run_id": run_id,
            "camera_id": camera.camera_id,
            "scenario": metadata["scenario"],
            "data_origin": "simulated",
            "acquisition_method": "opencv_rendering",
            "width": camera.width,
            "height": camera.height,
            "fps": camera.fps,
            "frame_count": frame_count,
            "duration_seconds": frame_count / camera.fps,
            "annotation_count": annotation_count,
            "bbox_format": "xyxy",
            "network_sha256": network_sha256,
            "recorded_network_verified": recorded_hash is not None,
            "visibility_policy": metadata.get("visibility_policy", "center_only"),
            "seed": metadata.get("seed", 42),
            "video_path": str(video_path),
            "annotations_path": str(annotations_path),
        }

        with (recording_dir / "metadata.json").open(
            "w", encoding="utf-8"
        ) as file:
            json.dump(result, file, indent=4)

        return result


synthetic_video_service = SyntheticVideoService()
