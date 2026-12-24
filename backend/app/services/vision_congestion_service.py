
import json
import math

from collections import Counter
from statistics import mean
from uuid import UUID

import cv2
import numpy as np

from app.core.camera_config import RECORDINGS_DIR

from app.core.vision_config import (
    VISION_RESULTS_DIR,
    VISION_REFERENCE_SPEED_KMH,
    MIN_CONGESTION_SPEED_COVERAGE,
)

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level,
)

from app.services.synthetic_video_service import (
    SyntheticVideoService,
)


class VisionCongestionService:

    @staticmethod
    def load_json(path):
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def create_road_mask(background_path):

        background = cv2.imread(
            str(background_path)
        )

        if background is None:
            raise FileNotFoundError(
                f"Cannot read background: {background_path}"
            )

        road_color = np.array(
            SyntheticVideoService.ROAD_COLOR,
            dtype=np.uint8,
        )

        road_mask = cv2.inRange(
            background,
            road_color,
            road_color,
        )

        road_pixels = cv2.countNonZero(road_mask)

        if road_pixels == 0:
            raise RuntimeError(
                "No road surface detected"
            )

        return road_mask, road_pixels

    @staticmethod
    def create_vehicle_mask(vehicles, width, height):

        vehicle_mask = np.zeros(
            (height, width),
            dtype=np.uint8,
        )

        for vehicle in vehicles:

            bbox = vehicle["bbox"]

            if len(bbox) != 4 or not all(
                math.isfinite(value)
                for value in bbox
            ):
                raise ValueError("Invalid bounding box")

            x1, y1, x2, y2 = bbox

            x1 = max(0, min(width, math.floor(x1)))
            y1 = max(0, min(height, math.floor(y1)))

            x2 = max(0, min(width, math.ceil(x2)))
            y2 = max(0, min(height, math.ceil(y2)))

            if x2 <= x1 or y2 <= y1:
                continue

            vehicle_mask[y1:y2, x1:x2] = 255

        return vehicle_mask

    def calculate_occupancy(
        self,
        vehicles,
        road_mask,
        road_pixels,
    ):

        height, width = road_mask.shape

        vehicle_mask = self.create_vehicle_mask(
            vehicles,
            width,
            height,
        )

        occupied_road_mask = cv2.bitwise_and(
            vehicle_mask,
            road_mask,
        )

        occupied_pixels = cv2.countNonZero(
            occupied_road_mask
        )

        occupancy = (
            occupied_pixels / road_pixels * 100
        )

        return round(occupancy, 4), occupied_pixels

    def calculate(self, vision_run_id):

        vision_run_id = str(UUID(vision_run_id))

        run_dir = (
            VISION_RESULTS_DIR / vision_run_id
        )

        metadata = self.load_json(
            run_dir / "metadata.json"
        )

        metrics_summary = self.load_json(
            run_dir / "metrics_summary.json"
        )

        if metadata["status"] != "completed":
            raise ValueError(
                "Vision processing is incomplete"
            )

        if metrics_summary["status"] != "completed":
            raise ValueError(
                "Traffic metrics are incomplete"
            )

        if metadata["data_origin"] != "simulated":
            raise ValueError(
                "A calibrated synthetic camera is required"
            )

        source_run_id = str(
            UUID(metadata["source_run_id"])
        )

        if (
            metrics_summary["vision_run_id"] != vision_run_id
            or metrics_summary["source_run_id"] != source_run_id
            or metrics_summary["camera_id"] != metadata["camera_id"]
        ):
            raise ValueError("Metrics metadata mismatch")

        recording_dir = (
            RECORDINGS_DIR / source_run_id
        )

        background_path = (
            recording_dir / "background.png"
        )

        road_mask, road_pixels = (
            self.create_road_mask(background_path)
        )

        height, width = road_mask.shape

        if (
            width != metadata["width"]
            or height != metadata["height"]
        ):
            raise ValueError(
                "Road mask resolution mismatch"
            )

        road_mask_path = run_dir / "road_mask.png"

        if not cv2.imwrite(
            str(road_mask_path),
            road_mask,
        ):
            raise RuntimeError(
                "Cannot save road mask"
            )

        metrics_path = run_dir / "metrics.jsonl"

        congestion_path = (
            run_dir / "congestion.jsonl"
        )

        summary_path = (
            run_dir / "congestion_summary.json"
        )

        temporary_path = (
            run_dir / "congestion.jsonl.tmp"
        )

        temporary_summary_path = (
            run_dir / "congestion_summary.json.tmp"
        )

        occupancies = []
        congestion_values = []
        level_counts = Counter()

        frame_count = 0
        unavailable_frames = 0
        previous_timestamp = None

        reference_speed = VISION_REFERENCE_SPEED_KMH

        if reference_speed <= 0:
            raise ValueError(
                "Invalid reference speed"
            )

        if not 0 <= MIN_CONGESTION_SPEED_COVERAGE <= 1:
            raise ValueError(
                "Invalid minimum speed coverage"
            )

        try:

            with metrics_path.open(
                "r", encoding="utf-8"
            ) as source, temporary_path.open(
                "w", encoding="utf-8"
            ) as output:

                for line in source:

                    frame = json.loads(line)

                    if frame["frame_index"] != frame_count:
                        raise ValueError(
                            "Invalid frame sequence"
                        )

                    if frame["camera_id"] != metadata["camera_id"]:
                        raise ValueError(
                            "Camera ID mismatch"
                        )

                    timestamp = float(
                        frame["timestamp_seconds"]
                    )

                    if not math.isfinite(timestamp):
                        raise ValueError(
                            "Invalid timestamp"
                        )

                    if (
                        previous_timestamp is not None
                        and timestamp <= previous_timestamp
                    ):
                        raise ValueError(
                            "Invalid timestamp sequence"
                        )

                    previous_timestamp = timestamp

                    vehicles = frame["vehicles"]

                    vehicle_count = frame["vehicle_count"]

                    if vehicle_count != len(vehicles):
                        raise ValueError(
                            "Vehicle count mismatch"
                        )

                    average_speed = frame[
                        "average_speed_kmh"
                    ]

                    speed_count = frame[
                        "speed_measurement_count"
                    ]

                    stopped_vehicles = frame[
                        "stopped_vehicles"
                    ]

                    if not (
                        0 <= stopped_vehicles
                        <= speed_count
                        <= vehicle_count
                    ):
                        raise ValueError(
                            "Invalid speed measurement counts"
                        )

                    speed_coverage = (
                        speed_count / vehicle_count
                        if vehicle_count > 0
                        else None
                    )

                    occupancy, occupied_pixels = (
                        self.calculate_occupancy(
                            vehicles,
                            road_mask,
                            road_pixels,
                        )
                    )

                    congestion_index = None
                    congestion_level = "unavailable"

                    stopped_ratio = (
                        stopped_vehicles / speed_count
                        if speed_count > 0
                        else None
                    )

                    if vehicle_count == 0:

                        congestion_index = 0.0
                        congestion_level = "free"

                    elif (
                        average_speed is not None
                        and math.isfinite(average_speed)
                        and average_speed >= 0
                        and speed_count > 0
                        and speed_coverage
                        >= MIN_CONGESTION_SPEED_COVERAGE
                    ):

                        # Use measured vehicles as the
                        # denominator for the stopped ratio.
                        congestion_index = (
                            calculate_congestion(
                                vehicle_count=speed_count,
                                average_speed=average_speed,
                                reference_speed=reference_speed,
                                occupancy=occupancy,
                                stopped_vehicles=stopped_vehicles,
                            )
                        )

                        congestion_level = (
                            get_congestion_level(
                                congestion_index
                            )
                        )

                    if congestion_index is None:

                        unavailable_frames += 1

                    else:

                        congestion_values.append(
                            congestion_index
                        )

                    level_counts[congestion_level] += 1

                    occupancies.append(occupancy)

                    result = {
                        "frame_index": frame_count,
                        "timestamp_seconds": timestamp,
                        "camera_id": frame["camera_id"],
                        "data_origin": metadata["data_origin"],
                        "acquisition_method": "computer_vision",
                        "vehicle_count": vehicle_count,
                        "average_speed_kmh": average_speed,
                        "reference_speed_kmh": reference_speed,
                        "stopped_vehicles": stopped_vehicles,
                        "stopped_ratio": stopped_ratio,
                        "speed_measurement_count": speed_count,
                        "speed_coverage": speed_coverage,
                        "road_pixels": road_pixels,
                        "occupied_road_pixels": occupied_pixels,
                        "occupancy_percentage": occupancy,
                        "occupancy_method": "bbox_road_area",
                        "congestion_index": congestion_index,
                        "congestion_level": congestion_level,
                    }

                    output.write(
                        json.dumps(
                            result,
                            allow_nan=False,
                        ) + "\n"
                    )

                    frame_count += 1

                    if frame_count % 200 == 0:

                        print(
                            f"Calculated congestion for "
                            f"{frame_count}/"
                            f"{metadata['frame_count']} frames",
                            flush=True,
                        )

            if frame_count == 0:
                raise RuntimeError(
                    "No frames processed"
                )

            if frame_count != metadata["frame_count"]:
                raise RuntimeError(
                    "Incomplete congestion calculation"
                )

            average_congestion = (
                round(mean(congestion_values), 4)
                if congestion_values
                else None
            )

            summary = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "camera_id": metadata["camera_id"],
                "data_origin": metadata["data_origin"],
                "acquisition_method": "computer_vision",
                "frame_count": frame_count,
                "duration_seconds": metadata[
                    "duration_seconds"
                ],
                "reference_speed_kmh": reference_speed,
                "road_pixels": road_pixels,
                "road_area_percentage": round(
                    road_pixels / (width * height) * 100,
                    4,
                ),
                "occupancy_method": "bbox_road_area",
                "average_occupancy_percentage": round(
                    mean(occupancies), 4
                ),
                "max_occupancy_percentage": max(
                    occupancies
                ),
                "min_occupancy_percentage": min(
                    occupancies
                ),
                "average_congestion_index": (
                    average_congestion
                ),
                "max_congestion_index": (
                    max(congestion_values)
                    if congestion_values
                    else None
                ),
                "overall_congestion_level": (
                    get_congestion_level(
                        average_congestion
                    )
                    if average_congestion is not None
                    else "unavailable"
                ),
                "congestion_level_distribution": {
                    level: level_counts[level]
                    for level in (
                        "free",
                        "moderate",
                        "heavy",
                        "severe",
                        "unavailable",
                    )
                },
                "valid_congestion_frames": len(
                    congestion_values
                ),
                "unavailable_congestion_frames": (
                    unavailable_frames
                ),
                "congestion_coverage_percentage": round(
                    len(congestion_values)
                    / frame_count * 100,
                    4,
                ),
                "minimum_speed_coverage": (
                    MIN_CONGESTION_SPEED_COVERAGE
                ),
                "road_mask": str(road_mask_path),
                "congestion_file": str(congestion_path),
                "status": "completed",
            }

            temporary_summary_path.write_text(
                json.dumps(
                    summary,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(congestion_path)

            temporary_summary_path.replace(
                summary_path
            )

            return summary

        except BaseException:

            temporary_path.unlink(missing_ok=True)

            temporary_summary_path.unlink(
                missing_ok=True
            )

            raise


vision_congestion_service = VisionCongestionService()
