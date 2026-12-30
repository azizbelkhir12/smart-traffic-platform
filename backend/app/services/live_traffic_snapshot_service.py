import math
import threading
import time

from app.core.routing_config import ROUTING_NETWORK_PATH
from app.core.network_validation import fingerprint

from app.core.simulation_config import (
    MAX_SNAPSHOT_AGE_SECONDS,
)

from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.congestion_service import (
    get_congestion_level,
)


class LiveTrafficSnapshotService:

    def __init__(self):

        self.lock = threading.Lock()

        self.snapshot = None
        self.published_at = None

    def publish(
        self,
        run_id,
        scenario,
        simulation_time,
        network_id,
        observations,
        road_metadata,
    ):

        collection_time = time.monotonic()

        # 1. Validate simulation metadata.

        if (
            not math.isfinite(simulation_time)
            or simulation_time < 0
        ):
            raise ValueError(
                "Invalid simulation time"
            )

        if not observations:
            raise ValueError(
                "No live traffic observations available"
            )

        # 2. Validate network compatibility.

        expected_network_id = fingerprint(ROUTING_NETWORK_PATH)

        if network_id != expected_network_id:
            raise ValueError(
                "Live traffic network mismatch"
            )

        edges = (
            routing_network_service.get_passenger_edges()
        )

        if not edges:
            raise ValueError(
                "Routing network is empty"
            )

        traffic_by_edge = {}

        distribution = {
            "free": 0,
            "moderate": 0,
            "heavy": 0,
            "severe": 0,
        }

        # 3. Build and validate traffic observations.

        for observation in observations:

            edge_id = observation["edge_id"]

            if edge_id not in edges:
                raise ValueError(
                    f"Unknown road edge: {edge_id}"
                )

            if edge_id in traffic_by_edge:
                raise ValueError(
                    f"Duplicate road observation: {edge_id}"
                )

            if edge_id not in road_metadata:
                raise ValueError(
                    f"Missing road metadata: {edge_id}"
                )

            if observation["simulation_time"] != simulation_time:
                raise ValueError(
                    f"Inconsistent simulation time: {edge_id}"
                )

            metadata = road_metadata[edge_id]

            road_segment_id = metadata["road_segment_id"]

            length_m = float(
                metadata["length_m"]
            )

            reference_speed_kmh = float(
                metadata["reference_speed_kmh"]
            )

            congestion = float(
                observation["congestion_index"]
            )

            if road_segment_id is None:
                raise ValueError(
                    f"Missing road segment ID: {edge_id}"
                )

            if (
                not math.isfinite(length_m)
                or length_m <= 0
            ):
                raise ValueError(
                    f"Invalid road length: {edge_id}"
                )

            if (
                not math.isfinite(reference_speed_kmh)
                or reference_speed_kmh <= 0
            ):
                raise ValueError(
                    f"Invalid reference speed: {edge_id}"
                )

            if (
                not math.isfinite(congestion)
                or not 0 <= congestion <= 1
            ):
                raise ValueError(
                    f"Invalid congestion index: {edge_id}"
                )

            level = get_congestion_level(congestion)

            distribution[level] += 1

            traffic_by_edge[edge_id] = {
                "road_segment_id":
                    road_segment_id,

                "edge_id":
                    edge_id,

                "length_m":
                    length_m,

                "reference_speed_kmh":
                    reference_speed_kmh,

                "vehicle_count":
                    observation["vehicle_count"],

                "average_speed_kmh":
                    observation["average_speed_kmh"],

                "occupancy":
                    observation["occupancy"],

                "stopped_vehicles":
                    observation["stopped_vehicles"],

                "congestion_index":
                    congestion,

                "congestion_level":
                    level,
            }

        if not traffic_by_edge:
            raise ValueError(
                "No valid live traffic observations"
            )

        # 4. Calculate network coverage.

        total_edges = len(edges)

        observed_edges = len(traffic_by_edge)

        missing_edges = sorted(
            set(edges) - set(traffic_by_edge)
        )

        coverage = (
            observed_edges / total_edges * 100
        )

        congestion_values = [
            traffic["congestion_index"]
            for traffic in traffic_by_edge.values()
        ]

        # 5. Create a complete routing snapshot.

        snapshot = {
            "run_id": str(run_id),

            "scenario": scenario,

            "simulation_time": simulation_time,

            "data_origin": "simulated",

            "acquisition_method": "traci",

            "observation_scope": "full_edge",

            "snapshot_source": "live",

            "network_id": network_id,

            "total_network_edges": total_edges,

            "database_observation_count": 0,

            "observed_edges": observed_edges,

            "missing_edge_count":
                len(missing_edges),

            "coverage_percentage":
                coverage,

            "average_edge_congestion": (
                sum(congestion_values)
                / len(congestion_values)
            ),

            "maximum_congestion":
                max(congestion_values),

            "congestion_distribution":
                distribution,

            "missing_edges":
                missing_edges,

            "traffic_by_edge":
                traffic_by_edge,
        }

        # 6. Publish the complete snapshot atomically.

        with self.lock:

            self.snapshot = snapshot

            self.published_at = collection_time

    def get_snapshot(self):

        with self.lock:

            if self.snapshot is None:
                raise ValueError(
                    "No live traffic snapshot available"
                )

            age = (
                time.monotonic() - self.published_at
            )

            if age > MAX_SNAPSHOT_AGE_SECONDS:
                raise ValueError(
                    "Live traffic snapshot is outdated"
                )

            # Consumers must treat this snapshot as read-only.

            return self.snapshot

    def get_status(self):

        with self.lock:

            if self.snapshot is None:

                return {
                    "available": False,
                    "reason": "No live snapshot available",
                }

            age = (
                time.monotonic() - self.published_at
            )

            available = (
                age <= MAX_SNAPSHOT_AGE_SECONDS
            )

            return {
                "available": available,

                "reason": (
                    None
                    if available
                    else "Live traffic snapshot is outdated"
                ),

                "run_id":
                    self.snapshot["run_id"],

                "scenario":
                    self.snapshot["scenario"],

                "simulation_time":
                    self.snapshot["simulation_time"],

                "snapshot_source":
                    "live",

                "data_origin":
                    self.snapshot["data_origin"],

                "acquisition_method":
                    self.snapshot["acquisition_method"],

                "snapshot_age_seconds":
                    round(age, 2),

                "max_snapshot_age_seconds":
                    MAX_SNAPSHOT_AGE_SECONDS,

                "total_network_edges":
                    self.snapshot["total_network_edges"],

                "observed_edges":
                    self.snapshot["observed_edges"],

                "missing_edge_count":
                    self.snapshot["missing_edge_count"],

                "coverage_percentage":
                    self.snapshot["coverage_percentage"],

                "average_edge_congestion":
                    self.snapshot["average_edge_congestion"],

                "maximum_congestion":
                    self.snapshot["maximum_congestion"],

                "congestion_distribution":
                    dict(
                        self.snapshot["congestion_distribution"]
                    ),
            }

    def clear(self):

        with self.lock:

            self.snapshot = None
            self.published_at = None


live_traffic_snapshot_service = LiveTrafficSnapshotService()
