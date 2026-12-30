import math

from app.core.routing_config import ROUTING_NETWORK_PATH

from app.core.network_validation import fingerprint

from app.repositories.route_repository import (
    route_repository,
)

from app.repositories.congestion_snapshot_repository import (
    congestion_snapshot_repository,
)

from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.congestion_service import (
    get_congestion_level,
)


class CongestionSnapshotService:

    def load_snapshot(
        self,
        db,
        run_id,
        simulation_time,
    ):

        if (
            not math.isfinite(simulation_time)
            or simulation_time < 0
        ):
            raise ValueError(
                "Invalid simulation time"
            )

        # 1. Validate the selected simulation snapshot.

        metadata = route_repository.get_simulation_snapshot(
            db=db,
            run_id=run_id,
            simulation_time=simulation_time,
        )

        # 2. Load the routing network.

        edges = (
            routing_network_service.get_passenger_edges()
        )

        network_id = fingerprint(ROUTING_NETWORK_PATH)

        # 3. Load traffic observations from PostgreSQL.

        observations = (
            congestion_snapshot_repository
            .get_snapshot_observations(
                db=db,
                run_id=run_id,
                simulation_time=simulation_time,
            )
        )

        if not observations:
            raise ValueError(
                "No traffic observations found"
            )

        traffic_by_edge = {}

        distribution = {
            "free": 0,
            "moderate": 0,
            "heavy": 0,
            "severe": 0,
        }

        # 4. Validate and organize observations.

        for observation in observations:

            edge_id = observation["edge_id"]

            if observation["network_id"] != network_id:
                raise ValueError(
                    "Traffic snapshot network mismatch"
                )

            if edge_id not in edges:
                raise ValueError(
                    f"Unknown road edge: {edge_id}"
                )

            if edge_id in traffic_by_edge:
                raise ValueError(
                    f"Duplicate road observation: {edge_id}"
                )

            congestion = float(
                observation["congestion_index"]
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
                    observation["road_segment_id"],

                "edge_id":
                    edge_id,

                "length_m":
                    float(observation["length_m"]),

                "reference_speed_kmh":
                    float(observation["reference_speed_kmh"]),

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

        # 5. Calculate traffic coverage.

        total_edges = len(edges)

        observed_edges = len(traffic_by_edge)

        missing_edges = sorted(
            set(edges) - set(traffic_by_edge)
        )

        coverage = (
            observed_edges / total_edges * 100
            if total_edges else 0.0
        )

        congestion_values = [
            traffic["congestion_index"]
            for traffic in traffic_by_edge.values()
        ]

        # 6. Return the validated snapshot.

        return {
            "run_id": str(run_id),

            "scenario": metadata["scenario"],

            "simulation_time": simulation_time,

            "data_origin": "simulated",

            "acquisition_method": "traci",

            "observation_scope": "full_edge",

            "network_id": network_id,

            "total_network_edges": total_edges,

            "database_observation_count":
                len(observations),

            "observed_edges": observed_edges,

            "missing_edge_count":
                len(missing_edges),

            "coverage_percentage": coverage,

            "average_edge_congestion": (
                sum(congestion_values)
                / len(congestion_values)
            ),

            "maximum_congestion":
                max(congestion_values),

            "congestion_distribution":
                distribution,

            "missing_edges": missing_edges,

            "traffic_by_edge": traffic_by_edge,
        }


congestion_snapshot_service = CongestionSnapshotService()
