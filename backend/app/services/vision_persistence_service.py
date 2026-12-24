
import json
import math

from uuid import UUID

from app.core.vision_config import (
    VISION_RESULTS_DIR,
)

from app.core.network_validation import (
    validate_network,
)

from app.repositories.traffic_repository import (
    traffic_repository,
)


class VisionPersistenceService:

    @staticmethod
    def load_json(path):

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def validate_number(
        value,
        name,
        minimum=0,
        maximum=None,
        nullable=False,
    ):

        if value is None and nullable:
            return

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"Invalid numeric value: {name}"
            )

        if value < minimum:
            raise ValueError(
                f"{name} below minimum"
            )

        if maximum is not None and value > maximum:
            raise ValueError(
                f"{name} above maximum"
            )

    def validate_observation(self, observation):

        edge_id = observation["edge_id"]

        if (
            not isinstance(edge_id, str)
            or not edge_id
            or edge_id.startswith(":")
        ):
            raise ValueError(
                "Invalid normal road segment"
            )

        if (
            observation["observation_scope"]
            != "camera_visible_segment"
        ):
            raise ValueError(
                "Invalid observation scope"
            )

        if (
            observation["occupancy_method"]
            != "bbox_visible_segment_area"
        ):
            raise ValueError(
                "Invalid occupancy method"
            )

        vehicle_count = observation["vehicle_count"]

        speed_count = observation[
            "speed_measurement_count"
        ]

        stopped = observation["stopped_vehicles"]

        if (
            type(vehicle_count) is not int
            or vehicle_count <= 0
        ):
            raise ValueError(
                "Invalid vehicle count"
            )

        if (
            type(speed_count) is not int
            or not 0 <= speed_count <= vehicle_count
        ):
            raise ValueError(
                "Invalid speed measurement count"
            )

        if stopped is not None:

            if (
                type(stopped) is not int
                or not 0 <= stopped <= speed_count
            ):
                raise ValueError(
                    "Invalid stopped vehicle count"
                )

        self.validate_number(
            observation["average_speed_kmh"],
            "average_speed_kmh",
            nullable=True,
        )

        self.validate_number(
            observation["occupancy"],
            "occupancy",
            maximum=100,
        )

        self.validate_number(
            observation["congestion_index"],
            "congestion_index",
            maximum=1,
            nullable=True,
        )

        if speed_count == 0:

            if (
                observation["average_speed_kmh"]
                is not None
                or observation["congestion_index"]
                is not None
                or stopped is not None
            ):
                raise ValueError(
                    "Measurements exist without "
                    "valid speed estimates"
                )

        else:

            if (
                observation["average_speed_kmh"]
                is None
                or stopped is None
            ):
                raise ValueError(
                    "Missing speed statistics"
                )

    def persist(self, vision_run_id):

        vision_run_id = str(
            UUID(str(vision_run_id))
        )

        run_dir = (
            VISION_RESULTS_DIR / vision_run_id
        )

        metadata = self.load_json(
            run_dir / "metadata.json"
        )

        summary = self.load_json(
            run_dir / "segment_metrics_summary.json"
        )

        if (
            metadata["status"] != "completed"
            or summary["status"] != "completed"
        ):
            raise ValueError(
                "Vision processing is incomplete"
            )

        if (
            summary["vision_run_id"] != vision_run_id
            or metadata["run_id"] != vision_run_id
        ):
            raise ValueError(
                "Vision run ID mismatch"
            )

        if (
            metadata["source_run_id"]
            != summary["source_run_id"]
        ):
            raise ValueError(
                "Source recording mismatch"
            )

        if (
            metadata["camera_id"]
            != summary["camera_id"]
        ):
            raise ValueError(
                "Camera ID mismatch"
            )

        if (
            metadata["data_origin"] != "simulated"
            or summary["data_origin"] != "simulated"
            or summary["acquisition_method"]
            != "computer_vision"
        ):
            raise ValueError(
                "Unsupported data provenance"
            )

        _, network_hash = validate_network(
            summary["scenario"]
        )

        if network_hash != summary["network_sha256"]:
            raise ValueError(
                "Network fingerprint mismatch"
            )

        observations = []

        observation_keys = set()

        previous_timestamp = -1.0
        previous_frame_index = -1

        sampled_frames = 0
        valid_count = 0
        unavailable_count = 0

        metrics_path = (
            run_dir / "segment_metrics.jsonl"
        )

        with metrics_path.open(
            encoding="utf-8"
        ) as source:

            for line in source:

                frame = json.loads(line)

                sampled_frames += 1

                timestamp = frame[
                    "timestamp_seconds"
                ]

                frame_index = frame["frame_index"]

                self.validate_number(
                    timestamp,
                    "timestamp_seconds",
                )

                if timestamp <= previous_timestamp:
                    raise ValueError(
                        "Invalid timestamp sequence"
                    )

                if (
                    type(frame_index) is not int
                    or frame_index <= previous_frame_index
                    or frame_index >= metadata["frame_count"]
                ):
                    raise ValueError(
                        "Invalid frame sequence"
                    )

                previous_timestamp = timestamp
                previous_frame_index = frame_index

                if (
                    frame["camera_id"]
                    != summary["camera_id"]
                ):
                    raise ValueError(
                        "Frame camera mismatch"
                    )

                if (
                    frame["data_origin"] != "simulated"
                    or frame["acquisition_method"]
                    != "computer_vision"
                ):
                    raise ValueError(
                        "Frame provenance mismatch"
                    )

                if (
                    frame["segment_count"]
                    != len(frame["observations"])
                ):
                    raise ValueError(
                        "Segment count mismatch"
                    )

                for observation in frame["observations"]:

                    self.validate_observation(
                        observation
                    )

                    key = (
                        observation["edge_id"],
                        timestamp,
                    )

                    if key in observation_keys:
                        raise ValueError(
                            "Duplicate source observation"
                        )

                    observation_keys.add(key)

                    if (
                        observation["congestion_index"]
                        is None
                    ):
                        unavailable_count += 1

                    else:
                        valid_count += 1

                    observations.append({
                        **observation,

                        "video_timestamp_seconds":
                            timestamp,
                    })

        if not observations:
            raise ValueError(
                "No segment observations to import"
            )

        if sampled_frames != summary["sampled_frames"]:
            raise ValueError(
                "Sampled frame count mismatch"
            )

        if (
            len(observations)
            != summary["total_observations"]
        ):
            raise ValueError(
                "Observation count mismatch"
            )

        if valid_count != summary["valid_observations"]:
            raise ValueError(
                "Valid observation count mismatch"
            )

        if (
            unavailable_count
            != summary["unavailable_observations"]
        ):
            raise ValueError(
                "Unavailable observation count mismatch"
            )

        unique_edges = {
            observation["edge_id"]
            for observation in observations
        }

        if (
            len(unique_edges)
            != summary["unique_road_segments"]
        ):
            raise ValueError(
                "Unique road segment count mismatch"
            )

        return traffic_repository.save_vision_run(
            metadata=summary,
            observations=observations,
        )


vision_persistence_service = VisionPersistenceService()
