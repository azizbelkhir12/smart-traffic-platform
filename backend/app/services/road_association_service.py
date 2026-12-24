
import json
import math

from uuid import UUID
from functools import lru_cache

import sumolib

from app.core.camera_config import (
    NETWORK_PATH,
    TRAJECTORIES_DIR,
)

from app.core.vision_config import (
    VISION_RESULTS_DIR,
)

from app.core.network_validation import (
    validate_network,
)

from app.core.segment_config import (
    LANE_SEARCH_RADIUS_M,
    LANE_DISTANCE_TOLERANCE_M,
    EDGE_AMBIGUITY_MARGIN_M,
    ASSOCIATION_VEHICLE_CLASS,
)


@lru_cache(maxsize=1)
def load_network(network_hash):

    return sumolib.net.readNet(
        str(NETWORK_PATH),
        withInternal=True,
    )


class RoadAssociationService:

    @staticmethod
    def load_json(path):

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def unassigned(reason):

        return {
            "edge_id": None,
            "lane_id": None,
            "distance_m": None,
            "reference_speed_kmh": None,
            "association_status": "unassigned",
            "association_reason": reason,
        }

    def associate_vehicle(self, network, vehicle):

        x = float(vehicle["world_x"])
        y = float(vehicle["world_y"])

        if not math.isfinite(x) or not math.isfinite(y):
            return self.unassigned(
                "invalid_coordinates"
            )

        nearby_lanes = network.getNeighboringLanes(
            x,
            y,
            r=LANE_SEARCH_RADIUS_M,
            includeJunctions=False,
        )

        candidates = {}

        for lane, distance in nearby_lanes:

            if not lane.allows(
                ASSOCIATION_VEHICLE_CLASS
            ):
                continue

            maximum_distance = (
                lane.getWidth() / 2
                + LANE_DISTANCE_TOLERANCE_M
            )

            if distance > maximum_distance:
                continue

            edge = lane.getEdge()
            edge_id = edge.getID()

            candidate = {
                "edge_id": edge_id,
                "lane_id": lane.getID(),
                "distance_m": float(distance),
                "reference_speed_kmh": (
                    lane.getSpeed() * 3.6
                ),
            }

            previous = candidates.get(edge_id)

            if (
                previous is None
                or distance < previous["distance_m"]
            ):
                candidates[edge_id] = candidate

        if not candidates:

            return self.unassigned(
                "no_compatible_lane"
            )

        ranked = sorted(
            candidates.values(),
            key=lambda item: item["distance_m"],
        )

        best = ranked[0]

        if len(ranked) > 1:

            difference = (
                ranked[1]["distance_m"]
                - best["distance_m"]
            )

            if difference < EDGE_AMBIGUITY_MARGIN_M:

                return self.unassigned(
                    "ambiguous_edges"
                )

        is_internal = best["edge_id"].startswith(":")

        return {
            "edge_id": best["edge_id"],
            "lane_id": best["lane_id"],

            "distance_m": round(
                best["distance_m"], 4
            ),

            "reference_speed_kmh": round(
                best["reference_speed_kmh"], 4
            ),

            "association_status": (
                "internal"
                if is_internal
                else "assigned"
            ),

            "association_reason": "nearest_lane",
        }

    def associate(self, vision_run_id):

        vision_run_id = str(
            UUID(str(vision_run_id))
        )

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
                "Calibrated synthetic video required"
            )

        source_run_id = str(
            UUID(metadata["source_run_id"])
        )

        source_metadata = self.load_json(
            TRAJECTORIES_DIR
            / source_run_id
            / "metadata.json"
        )

        if (
            source_metadata["camera_id"]
            != metadata["camera_id"]
        ):
            raise ValueError(
                "Camera metadata mismatch"
            )

        scenario = source_metadata["scenario"]

        _, network_hash = validate_network(
            scenario
        )

        if (
            source_metadata.get("network_sha256")
            != network_hash
        ):
            raise ValueError(
                "Network fingerprint mismatch"
            )

        network = load_network(network_hash)

        metrics_path = run_dir / "metrics.jsonl"

        output_path = (
            run_dir / "road_associations.jsonl"
        )

        temporary_path = output_path.with_suffix(
            ".jsonl.tmp"
        )

        summary_path = (
            run_dir / "road_association_summary.json"
        )

        summary_temp = summary_path.with_suffix(
            ".json.tmp"
        )

        counts = {
            "assigned": 0,
            "internal": 0,
            "unassigned": 0,
        }

        reasons = {}
        associated_edges = set()
        internal_edges = set()

        total_vehicles = 0
        frame_count = 0

        try:

            with (
                metrics_path.open(
                    "r", encoding="utf-8"
                ) as source,

                temporary_path.open(
                    "w", encoding="utf-8"
                ) as destination,
            ):

                for line in source:

                    frame = json.loads(line)

                    if frame["frame_index"] != frame_count:
                        raise ValueError(
                            "Invalid frame sequence"
                        )

                    if (
                        frame["camera_id"]
                        != metadata["camera_id"]
                    ):
                        raise ValueError(
                            "Invalid frame camera"
                        )

                    if (
                        len(frame["vehicles"])
                        != frame["vehicle_count"]
                    ):
                        raise ValueError(
                            "Vehicle count mismatch"
                        )

                    vehicles = []

                    frame_counts = {
                        "assigned": 0,
                        "internal": 0,
                        "unassigned": 0,
                    }

                    for vehicle in frame["vehicles"]:

                        association = self.associate_vehicle(
                            network,
                            vehicle,
                        )

                        status = association[
                            "association_status"
                        ]

                        reason = association[
                            "association_reason"
                        ]

                        counts[status] += 1
                        frame_counts[status] += 1

                        reasons[reason] = (
                            reasons.get(reason, 0) + 1
                        )

                        if status == "assigned":

                            associated_edges.add(
                                association["edge_id"]
                            )

                        elif status == "internal":

                            internal_edges.add(
                                association["edge_id"]
                            )

                        vehicles.append({
                            **vehicle,
                            **association,
                        })

                    total_vehicles += len(vehicles)

                    output = {
                        "frame_index": frame_count,

                        "timestamp_seconds":
                            frame["timestamp_seconds"],

                        "camera_id":
                            frame["camera_id"],

                        "data_origin": "simulated",

                        "acquisition_method":
                            "computer_vision",

                        "vehicle_count": len(vehicles),

                        "assigned_vehicles":
                            frame_counts["assigned"],

                        "internal_vehicles":
                            frame_counts["internal"],

                        "unassigned_vehicles":
                            frame_counts["unassigned"],

                        "vehicles": vehicles,
                    }

                    destination.write(
                        json.dumps(
                            output,
                            allow_nan=False,
                        ) + "\n"
                    )

                    frame_count += 1

                    if frame_count % 200 == 0:

                        print(
                            f"Associated {frame_count}/"
                            f"{metadata['frame_count']} "
                            "frames",
                            flush=True,
                        )

            if frame_count != metadata["frame_count"]:
                raise ValueError(
                    "Incomplete frame processing"
                )

            if total_vehicles != metadata["total_detections"]:
                raise ValueError(
                    "Total vehicle count mismatch"
                )

            if sum(counts.values()) != total_vehicles:
                raise ValueError(
                    "Association count mismatch"
                )

            resolved = (
                counts["assigned"]
                + counts["internal"]
            )

            summary = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "scenario": scenario,
                "camera_id": metadata["camera_id"],
                "network_sha256": network_hash,

                "data_origin": "simulated",
                "acquisition_method": "computer_vision",

                "frame_count": frame_count,

                "total_vehicle_instances":
                    total_vehicles,

                "assigned_vehicle_instances":
                    counts["assigned"],

                "internal_vehicle_instances":
                    counts["internal"],

                "unassigned_vehicle_instances":
                    counts["unassigned"],

                "association_coverage_percentage": (
                    round(
                        resolved / total_vehicles * 100,
                        4,
                    )
                    if total_vehicles
                    else None
                ),

                "normal_road_coverage_percentage": (
                    round(
                        counts["assigned"]
                        / total_vehicles * 100,
                        4,
                    )
                    if total_vehicles
                    else None
                ),

                "unique_road_segments":
                    len(associated_edges),

                "unique_internal_edges":
                    len(internal_edges),

                "associated_edge_ids":
                    sorted(associated_edges),

                "internal_edge_ids":
                    sorted(internal_edges),

                "association_reasons": reasons,

                "search_radius_m":
                    LANE_SEARCH_RADIUS_M,

                "ambiguity_margin_m":
                    EDGE_AMBIGUITY_MARGIN_M,

                "association_file":
                    str(output_path),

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


road_association_service = RoadAssociationService()
