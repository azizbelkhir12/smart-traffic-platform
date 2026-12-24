
import json
import math

from collections import deque
from pathlib import Path
from statistics import mean
from uuid import UUID

from app.core.camera_config import TRAJECTORIES_DIR

from app.core.vision_config import (
    VISION_RESULTS_DIR,
    SPEED_WINDOW_SECONDS,
    MIN_SPEED_HISTORY_SECONDS,
    MAX_TRACK_GAP_SECONDS,
    STOPPED_SPEED_THRESHOLD_KMH,
    MAX_VALID_SPEED_KMH,
    BOUNDARY_MARGIN_PIXELS,
)


class TrafficMetricsService:

    @staticmethod
    def load_json(path):
        return json.loads(
            Path(path).read_text(encoding="utf-8")
        )

    @staticmethod
    def pixel_to_world(center_x, center_y, camera):
        scale_x = (
            camera["view_width_m"] / camera["width"]
        )

        scale_y = (
            camera["view_height_m"] / camera["height"]
        )

        world_x = (
            camera["x"]
            - camera["view_width_m"] / 2
            + center_x * scale_x
        )

        world_y = (
            camera["y"]
            + camera["view_height_m"] / 2
            - center_y * scale_y
        )

        return world_x, world_y

    @staticmethod
    def touches_boundary(bbox, width, height):
        x1, y1, x2, y2 = bbox
        margin = BOUNDARY_MARGIN_PIXELS

        return (
            x1 <= margin
            or y1 <= margin
            or x2 >= width - margin
            or y2 >= height - margin
        )

    @staticmethod
    def estimate_speed(history):
        if len(history) < 2:
            return None

        first = history[0]
        last = history[-1]

        elapsed = last[0] - first[0]

        if elapsed < MIN_SPEED_HISTORY_SECONDS:
            return None

        # Estimate velocity using linear regression
        # over the recent position history.

        times = [point[0] for point in history]
        positions_x = [point[1] for point in history]
        positions_y = [point[2] for point in history]

        mean_t = mean(times)
        mean_x = mean(positions_x)
        mean_y = mean(positions_y)

        denominator = sum(
            (t - mean_t) ** 2
            for t in times
        )

        if denominator <= 0:
            return None

        velocity_x = sum(
            (t - mean_t) * (x - mean_x)
            for t, x in zip(times, positions_x)
        ) / denominator

        velocity_y = sum(
            (t - mean_t) * (y - mean_y)
            for t, y in zip(times, positions_y)
        ) / denominator

        speed_kmh = (
            math.hypot(velocity_x, velocity_y) * 3.6
        )

        if (
            not math.isfinite(speed_kmh)
            or speed_kmh > MAX_VALID_SPEED_KMH
        ):
            return None

        return round(speed_kmh, 3)

    def update_track(
        self,
        histories,
        track_id,
        timestamp,
        world_x,
        world_y,
    ):
        history = histories.setdefault(
            track_id,
            deque(),
        )

        if history:
            gap = timestamp - history[-1][0]

            if (
                gap <= 0
                or gap > MAX_TRACK_GAP_SECONDS
            ):
                history.clear()

        history.append(
            (timestamp, world_x, world_y)
        )

        while (
            len(history) > 1
            and timestamp - history[0][0]
            > SPEED_WINDOW_SECONDS + 1e-6
        ):
            history.popleft()

        return self.estimate_speed(history)

    def calculate(self, vision_run_id):

        vision_run_id = str(UUID(vision_run_id))

        run_dir = VISION_RESULTS_DIR / vision_run_id

        metadata = self.load_json(
            run_dir / "metadata.json"
        )

        if metadata["status"] != "completed":
            raise ValueError(
                "Vision processing is not completed"
            )

        if metadata["data_origin"] != "simulated":
            raise ValueError(
                "A calibrated virtual camera is required"
            )

        source_run_id = str(
            UUID(metadata["source_run_id"])
        )

        # Read camera calibration only.
        # Do not read ground-truth vehicle trajectories.
        source_metadata = self.load_json(
            TRAJECTORIES_DIR
            / source_run_id
            / "metadata.json"
        )

        camera = source_metadata["camera"]

        if camera["camera_id"] != metadata["camera_id"]:
            raise ValueError("Camera ID mismatch")

        if (
            camera["width"] != metadata["width"]
            or camera["height"] != metadata["height"]
        ):
            raise ValueError(
                "Camera resolution mismatch"
            )

        if not math.isclose(
            float(camera["fps"]),
            float(metadata["fps"]),
        ):
            raise ValueError("Camera FPS mismatch")

        if (
            camera["view_width_m"] <= 0
            or camera["view_height_m"] <= 0
        ):
            raise ValueError(
                "Invalid camera calibration"
            )

        tracking_path = run_dir / "tracking.jsonl"

        metrics_path = run_dir / "metrics.jsonl"

        summary_path = (
            run_dir / "metrics_summary.json"
        )

        temporary_path = (
            run_dir / "metrics.jsonl.tmp"
        )

        histories = {}
        unique_tracks = set()

        frame_count = 0
        total_vehicle_instances = 0
        total_tracked_instances = 0
        total_speed_measurements = 0
        total_stopped_instances = 0
        total_speed = 0.0
        max_speed = 0.0
        max_vehicle_count = 0

        previous_timestamp = None

        try:
            with tracking_path.open(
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

                    if frame["camera_id"] != camera["camera_id"]:
                        raise ValueError(
                            "Unexpected camera ID"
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
                            "Non-increasing timestamps"
                        )

                    previous_timestamp = timestamp

                    vehicles = frame["vehicles"]

                    if frame["vehicle_count"] != len(vehicles):
                        raise ValueError(
                            "Vehicle count mismatch"
                        )

                    # Remove expired position histories.
                    expired = [
                        track_id
                        for track_id, history
                        in histories.items()
                        if history
                        and timestamp - history[-1][0]
                        > MAX_TRACK_GAP_SECONDS
                    ]

                    for track_id in expired:
                        del histories[track_id]

                    frame_speeds = []
                    frame_vehicles = []
                    frame_track_ids = set()

                    stopped_count = 0

                    for vehicle in vehicles:

                        track_id = vehicle["track_id"]

                        world_x, world_y = (
                            self.pixel_to_world(
                                vehicle["center_x"],
                                vehicle["center_y"],
                                camera,
                            )
                        )

                        speed_kmh = None

                        if track_id is not None:

                            if track_id in frame_track_ids:
                                raise ValueError(
                                    "Duplicate tracking ID"
                                )

                            frame_track_ids.add(track_id)
                            unique_tracks.add(track_id)

                            total_tracked_instances += 1

                            if self.touches_boundary(
                                vehicle["bbox"],
                                camera["width"],
                                camera["height"],
                            ):
                                histories.pop(
                                    track_id, None
                                )

                            else:
                                speed_kmh = self.update_track(
                                    histories,
                                    track_id,
                                    timestamp,
                                    world_x,
                                    world_y,
                                )

                        is_stopped = None

                        if speed_kmh is not None:

                            frame_speeds.append(speed_kmh)

                            is_stopped = (
                                speed_kmh
                                < STOPPED_SPEED_THRESHOLD_KMH
                            )

                            if is_stopped:
                                stopped_count += 1

                        frame_vehicles.append({
                            "track_id": track_id,
                            "confidence": vehicle["confidence"],
                            "bbox": vehicle["bbox"],
                            "world_x": round(world_x, 4),
                            "world_y": round(world_y, 4),
                            "speed_kmh": speed_kmh,
                            "is_stopped": is_stopped,
                        })

                    vehicle_count = len(vehicles)

                    speed_count = len(frame_speeds)

                    average_speed = (
                        round(mean(frame_speeds), 3)
                        if frame_speeds
                        else None
                    )

                    speed_coverage = (
                        speed_count / vehicle_count
                        if vehicle_count > 0
                        else None
                    )

                    frame_metrics = {
                        "frame_index": frame_count,
                        "timestamp_seconds": timestamp,
                        "camera_id": camera["camera_id"],
                        "data_origin": metadata["data_origin"],
                        "acquisition_method": "computer_vision",
                        "vehicle_count": vehicle_count,
                        "tracked_vehicle_count": len(
                            frame_track_ids
                        ),
                        "unique_tracks_so_far": len(
                            unique_tracks
                        ),
                        "average_speed_kmh": average_speed,
                        "speed_measurement_count": speed_count,
                        "speed_coverage": speed_coverage,
                        "stopped_vehicles": stopped_count,
                        "unknown_speed_vehicles": (
                            vehicle_count - speed_count
                        ),
                        "vehicles": frame_vehicles,
                    }

                    output.write(
                        json.dumps(
                            frame_metrics,
                            allow_nan=False,
                        ) + "\n"
                    )

                    total_vehicle_instances += vehicle_count

                    total_speed_measurements += speed_count

                    total_stopped_instances += stopped_count

                    total_speed += sum(frame_speeds)

                    max_vehicle_count = max(
                        max_vehicle_count,
                        vehicle_count,
                    )

                    if frame_speeds:
                        max_speed = max(
                            max_speed,
                            max(frame_speeds),
                        )

                    frame_count += 1

                    if frame_count % 200 == 0:
                        print(
                            f"Calculated metrics for "
                            f"{frame_count}/"
                            f"{metadata['frame_count']} frames",
                            flush=True,
                        )

            if frame_count == 0:
                raise RuntimeError("No frames processed")

            if frame_count != metadata["frame_count"]:
                raise RuntimeError(
                    "Incomplete tracking data"
                )

            if (
                total_vehicle_instances
                != metadata["total_detections"]
            ):
                raise RuntimeError(
                    "Detection total mismatch"
                )

            if (
                len(unique_tracks)
                != metadata["unique_track_count"]
            ):
                raise RuntimeError(
                    "Unique tracking ID mismatch"
                )

            summary = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "camera_id": camera["camera_id"],
                "data_origin": metadata["data_origin"],
                "acquisition_method": "computer_vision",
                "frame_count": frame_count,
                "duration_seconds": metadata[
                    "duration_seconds"
                ],
                "unique_track_count": len(unique_tracks),
                "total_vehicle_instances": (
                    total_vehicle_instances
                ),
                "total_tracked_instances": (
                    total_tracked_instances
                ),
                "average_vehicle_count": round(
                    total_vehicle_instances / frame_count,
                    4,
                ),
                "max_vehicle_count": max_vehicle_count,
                "average_speed_kmh": (
                    round(
                        total_speed
                        / total_speed_measurements,
                        3,
                    )
                    if total_speed_measurements > 0
                    else None
                ),
                "max_speed_kmh": (
                    round(max_speed, 3)
                    if total_speed_measurements > 0
                    else None
                ),
                "total_speed_measurements": (
                    total_speed_measurements
                ),
                "speed_coverage_percentage": (
                    round(
                        total_speed_measurements
                        / total_vehicle_instances * 100,
                        3,
                    )
                    if total_vehicle_instances > 0
                    else None
                ),
                "average_stopped_vehicles": round(
                    total_stopped_instances / frame_count,
                    4,
                ),
                "stopped_percentage": (
                    round(
                        total_stopped_instances
                        / total_speed_measurements * 100,
                        3,
                    )
                    if total_speed_measurements > 0
                    else None
                ),
                "speed_window_seconds": SPEED_WINDOW_SECONDS,
                "stopped_threshold_kmh": (
                    STOPPED_SPEED_THRESHOLD_KMH
                ),
                "metrics_file": str(metrics_path),
                "status": "completed",
            }

            temporary_path.replace(metrics_path)

            summary_path.write_text(
                json.dumps(summary, indent=4),
                encoding="utf-8",
            )

            return summary

        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise


traffic_metrics_service = TrafficMetricsService()
