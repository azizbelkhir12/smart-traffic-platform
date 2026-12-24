
import json

from collections import defaultdict
from pathlib import Path
from statistics import mean
from uuid import UUID

import cv2
import numpy as np

from app.core.camera_config import (
    TRAJECTORIES_DIR,
)

from app.core.vision_config import (
    VISION_RESULTS_DIR,
)

from app.core.segment_config import (
    SEGMENT_COLLECTION_INTERVAL_SECONDS,
    MIN_SEGMENT_SPEED_COVERAGE,
    MIN_VISIBLE_ROAD_PIXELS,
    ASSOCIATION_VEHICLE_CLASS,
)

from app.core.network_validation import (
    validate_network,
)

from app.services.virtual_camera_service import (
    VirtualCamera,
)

from app.services.road_association_service import (
    load_network,
)

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level,
)

from app.services.vision_congestion_service import (
    vision_congestion_service,
)


class SegmentMetricsService:

    @staticmethod
    def load_json(path):

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    def create_segment_mask(self, edge, camera):

        mask = np.zeros(
            (camera.height, camera.width),
            dtype=np.uint8,
        )

        for lane in edge.getLanes():

            if not lane.allows(
                ASSOCIATION_VEHICLE_CLASS
            ):
                continue

            shape = lane.getShape()

            if len(shape) < 2:
                continue

            points = np.array(
                [
                    camera.world_to_pixel(x, y)
                    for x, y in shape
                ],
                dtype=np.int32,
            )

            thickness = max(
                1,
                round(
                    lane.getWidth()
                    * camera.width
                    / camera.view_width_m
                ),
            )

            cv2.polylines(
                mask,
                [points],
                isClosed=False,
                color=255,
                thickness=thickness,
            )

        return mask

    def prepare_segments(
        self,
        network,
        camera,
        edge_ids,
    ):

        segments = {}

        for edge_id in edge_ids:

            if edge_id.startswith(":"):
                continue

            edge = network.getEdge(edge_id)

            mask = self.create_segment_mask(
                edge,
                camera,
            )

            road_pixels = cv2.countNonZero(mask)

            if road_pixels < MIN_VISIBLE_ROAD_PIXELS:
                continue

            segments[edge_id] = {
                "mask": mask,
                "road_pixels": road_pixels,
                "reference_speed_kmh":
                    edge.getSpeed() * 3.6,
                "length_m": edge.getLength(),
            }

        return segments

    def calculate_segment(
        self,
        edge_id,
        segment,
        vehicles,
    ):

        vehicle_count = len(vehicles)

        speeds = [
            vehicle["speed_kmh"]
            for vehicle in vehicles
            if vehicle["speed_kmh"] is not None
        ]

        speed_count = len(speeds)

        average_speed = (
            mean(speeds)
            if speeds
            else None
        )

        stopped_vehicles = sum(
            vehicle["is_stopped"] is True
            for vehicle in vehicles
        )

        speed_coverage = (
            speed_count / vehicle_count
            if vehicle_count
            else None
        )

        occupancy, occupied_pixels = (
            vision_congestion_service.calculate_occupancy(
                vehicles,
                segment["mask"],
                segment["road_pixels"],
            )
        )

        reference_speed = segment[
            "reference_speed_kmh"
        ]

        congestion_index = None
        congestion_level = "unavailable"

        if (
            vehicle_count > 0
            and average_speed is not None
            and speed_coverage
            >= MIN_SEGMENT_SPEED_COVERAGE
            and reference_speed > 0
        ):

            congestion_index = calculate_congestion(
                vehicle_count=speed_count,
                average_speed=average_speed,
                reference_speed=reference_speed,
                occupancy=occupancy,
                stopped_vehicles=stopped_vehicles,
            )

            congestion_level = get_congestion_level(
                congestion_index
            )

        return {
            "edge_id": edge_id,

            "vehicle_count": vehicle_count,

            "average_speed_kmh": (
                round(average_speed, 4)
                if average_speed is not None
                else None
            ),

            "reference_speed_kmh": round(
                reference_speed, 4
            ),

            "speed_measurement_count": speed_count,

            "speed_coverage": (
                round(speed_coverage, 4)
                if speed_coverage is not None
                else None
            ),

            "stopped_vehicles": (
                stopped_vehicles
                if speed_count
                else None
            ),

            "unknown_speed_vehicles":
                vehicle_count - speed_count,

            "occupancy": occupancy,

            "occupancy_method":
                "bbox_visible_segment_area",

            "road_pixels": segment["road_pixels"],

            "occupied_road_pixels": occupied_pixels,

            "congestion_index": congestion_index,

            "congestion_level": congestion_level,

            "observation_scope":
                "camera_visible_segment",
        }

    def calculate(self, vision_run_id):

        vision_run_id = str(
            UUID(str(vision_run_id))
        )

        run_dir = (
            VISION_RESULTS_DIR / vision_run_id
        )

        metadata = self.load_json(
            run_dir / "metadata.json"
        )

        association_summary = self.load_json(
            run_dir / "road_association_summary.json"
        )

        if association_summary["status"] != "completed":
            raise ValueError(
                "Road association is incomplete"
            )

        if (
            association_summary["vision_run_id"]
            != vision_run_id
        ):
            raise ValueError("Vision run mismatch")

        source_run_id = str(
            UUID(metadata["source_run_id"])
        )

        if (
            association_summary["source_run_id"]
            != source_run_id
        ):
            raise ValueError("Source run mismatch")

        source_metadata = self.load_json(
            TRAJECTORIES_DIR
            / source_run_id
            / "metadata.json"
        )

        scenario = source_metadata["scenario"]

        _, network_hash = validate_network(
            scenario
        )

        if (
            network_hash
            != association_summary["network_sha256"]
            or network_hash
            != source_metadata["network_sha256"]
        ):
            raise ValueError(
                "Network fingerprint mismatch"
            )

        camera = VirtualCamera(
            **source_metadata["camera"]
        )

        if camera.camera_id != metadata["camera_id"]:
            raise ValueError("Camera mismatch")

        network = load_network(network_hash)

        segments = self.prepare_segments(
            network,
            camera,
            association_summary["associated_edge_ids"],
        )

        if not segments:
            raise ValueError(
                "No eligible road segments"
            )

        fps = float(metadata["fps"])

        if fps <= 0:
            raise ValueError("Invalid FPS")

        interval_frames = max(
            1,
            round(
                fps
                * SEGMENT_COLLECTION_INTERVAL_SECONDS
            ),
        )

        source_path = (
            run_dir / "road_associations.jsonl"
        )

        output_path = (
            run_dir / "segment_metrics.jsonl"
        )

        temporary_path = output_path.with_suffix(
            ".jsonl.tmp"
        )

        summary_path = (
            run_dir / "segment_metrics_summary.json"
        )

        summary_temp = summary_path.with_suffix(
            ".json.tmp"
        )

        processed_frames = 0
        sampled_frames = 0
        total_observations = 0
        valid_observations = 0
        unavailable_observations = 0
        skipped_vehicle_instances = 0

        statistics = defaultdict(
            lambda: {
                "observations": 0,
                "vehicle_counts": [],
                "speeds": [],
                "occupancies": [],
                "congestion_indices": [],
            }
        )

        try:

            with (
                source_path.open(
                    encoding="utf-8"
                ) as source,

                temporary_path.open(
                    "w", encoding="utf-8"
                ) as destination,
            ):

                for line in source:

                    frame = json.loads(line)

                    frame_index = frame["frame_index"]

                    if frame_index != processed_frames:
                        raise ValueError(
                            "Invalid frame sequence"
                        )

                    if (
                        frame["camera_id"]
                        != camera.camera_id
                    ):
                        raise ValueError(
                            "Invalid camera"
                        )

                    processed_frames += 1

                    if frame_index % interval_frames != 0:
                        continue

                    sampled_frames += 1

                    grouped = defaultdict(list)

                    for vehicle in frame["vehicles"]:

                        if (
                            vehicle["association_status"]
                            != "assigned"
                        ):
                            continue

                        edge_id = vehicle["edge_id"]

                        if edge_id not in segments:
                            skipped_vehicle_instances += 1
                            continue

                        grouped[edge_id].append(vehicle)

                    observations = []

                    # Only emit observations for roads
                    # with associated vehicles.
                    # Missing observations do not mean
                    # that the road is empty.

                    for edge_id, vehicles in grouped.items():

                        observation = self.calculate_segment(
                            edge_id,
                            segments[edge_id],
                            vehicles,
                        )

                        observations.append(
                            observation
                        )

                        total_observations += 1

                        stats = statistics[edge_id]

                        stats["observations"] += 1

                        stats["vehicle_counts"].append(
                            observation["vehicle_count"]
                        )

                        stats["occupancies"].append(
                            observation["occupancy"]
                        )

                        speed = observation[
                            "average_speed_kmh"
                        ]

                        if speed is not None:
                            stats["speeds"].append(speed)

                        index = observation[
                            "congestion_index"
                        ]

                        if index is not None:

                            valid_observations += 1

                            stats[
                                "congestion_indices"
                            ].append(index)

                        else:

                            unavailable_observations += 1

                    output = {
                        "frame_index": frame_index,

                        "timestamp_seconds":
                            frame["timestamp_seconds"],

                        "camera_id": camera.camera_id,

                        "data_origin": "simulated",

                        "acquisition_method":
                            "computer_vision",

                        "unassigned_vehicles":
                            frame["unassigned_vehicles"],

                        "internal_vehicles":
                            frame["internal_vehicles"],

                        "segment_count":
                            len(observations),

                        "observations": observations,
                    }

                    destination.write(
                        json.dumps(
                            output,
                            allow_nan=False,
                        ) + "\n"
                    )

                    if sampled_frames % 30 == 0:

                        print(
                            f"Processed {sampled_frames} "
                            "sampled frames",
                            flush=True,
                        )

            if processed_frames != metadata["frame_count"]:
                raise ValueError(
                    "Incomplete frame processing"
                )

            segment_statistics = []

            for edge_id, stats in statistics.items():

                indices = stats[
                    "congestion_indices"
                ]

                average_index = (
                    round(mean(indices), 4)
                    if indices
                    else None
                )

                segment_statistics.append({
                    "edge_id": edge_id,

                    "observations":
                        stats["observations"],

                    "average_vehicle_count": round(
                        mean(stats["vehicle_counts"]),
                        4,
                    ),

                    "max_vehicle_count": max(
                        stats["vehicle_counts"]
                    ),

                    "average_speed_kmh": (
                        round(mean(stats["speeds"]), 4)
                        if stats["speeds"]
                        else None
                    ),

                    "average_occupancy": round(
                        mean(stats["occupancies"]),
                        4,
                    ),

                    "valid_congestion_observations":
                        len(indices),

                    "average_congestion_index":
                        average_index,

                    "congestion_level": (
                        get_congestion_level(
                            average_index
                        )
                        if average_index is not None
                        else "unavailable"
                    ),
                })

            segment_statistics.sort(
                key=lambda item: (
                    item["average_congestion_index"]
                    if item["average_congestion_index"]
                    is not None
                    else -1
                ),
                reverse=True,
            )

            summary = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "scenario": scenario,
                "camera_id": camera.camera_id,
                "network_sha256": network_hash,

                "data_origin": "simulated",

                "acquisition_method":
                    "computer_vision",

                "observation_scope":
                    "camera_visible_segment",

                "occupancy_method":
                    "bbox_visible_segment_area",

                "processed_frames": processed_frames,

                "sampled_frames": sampled_frames,

                "collection_interval_seconds":
                    interval_frames / fps,

                "unique_road_segments":
                    len(segment_statistics),

                "total_observations":
                    total_observations,

                "valid_observations":
                    valid_observations,

                "unavailable_observations":
                    unavailable_observations,

                "skipped_vehicle_instances":
                    skipped_vehicle_instances,

                "congestion_coverage_percentage": (
                    round(
                        valid_observations
                        / total_observations * 100,
                        4,
                    )
                    if total_observations
                    else None
                ),

                "segment_statistics":
                    segment_statistics,

                "metrics_file": str(output_path),

                "status": "completed",
            }

            summary_temp.write_text(
                json.dumps(
                    summary,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(output_path)
            summary_temp.replace(summary_path)

            return summary

        except Exception:

            temporary_path.unlink(
                missing_ok=True
            )

            summary_temp.unlink(
                missing_ok=True
            )

            raise


segment_metrics_service = SegmentMetricsService()
