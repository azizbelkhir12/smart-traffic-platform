import math
import time

from app.services.route_congestion_service import (
    route_congestion_service,
)

from app.services.route_recommendation_service import (
    route_recommendation_service,
)

from app.services.travel_duration_service import (
    travel_duration_service,
)

from app.services.live_traffic_snapshot_service import (
    live_traffic_snapshot_service,
)


class RouteReevaluationService:

    def calculate_route_congestion(
        self,
        route,
        snapshot,
    ):

        traffic_by_edge = snapshot["traffic_by_edge"]

        matched_segments = []

        total_length = 0.0

        for segment in route["segments"]:

            edge_id = segment["edge_id"]

            length = float(
                segment["travelled_length_m"]
            )

            if not math.isfinite(length) or length < 0:

                raise ValueError(
                    "Invalid travelled length"
                )

            if length == 0:
                continue

            total_length += length

            observation = traffic_by_edge.get(
                edge_id
            )

            if observation is None:
                continue

            matched_segments.append({
                "edge_id": edge_id,

                "matched_length_m": length,

                "congestion_index":
                    observation["congestion_index"],
            })

        if not math.isclose(
            total_length,
            route["distance_m"],
            rel_tol=1e-9,
            abs_tol=1e-6,
        ):

            raise ValueError(
                "Route distance mismatch"
            )

        matching_result = {
            "route_id": route["id"],

            "route_length_m": total_length,

            "matched_segments": matched_segments,
        }

        return route_congestion_service.calculate(
            matching_result
        )

    def reevaluate_route(
        self,
        route,
        snapshot,
    ):

        # 1. Recalculate congestion.

        traffic = self.calculate_route_congestion(
            route=route,
            snapshot=snapshot,
        )

        # 2. Recalculate estimated duration.

        duration = travel_duration_service.estimate_route(
            route=route,
            snapshot=snapshot,
        )

        # 3. Preserve the existing route geometry.

        return {
            **route,

            **duration,

            "traffic": traffic,

            "rank": None,

            "recommended": False,
        }

    def reevaluate_with_snapshot(
        self,
        previous_result,
        snapshot,
    ):

        started_at = time.perf_counter()

        routes = previous_result["routes"]

        if not routes:

            raise ValueError(
                "No existing routes to reevaluate"
            )

                # 1. Verify network compatibility.

        previous_network_id = previous_result.get(
            "network_id"
        )

        if (
            previous_network_id is None
            or previous_network_id != snapshot["network_id"]
        ):

            raise ValueError(
                "Routing network has changed. "
                "A new journey must be calculated."
            )

        same_run = (
            previous_result["run_id"]
            == snapshot["run_id"]
        )

        previous_time = previous_result[
            "simulation_time"
        ]

        current_time = snapshot[
            "simulation_time"
        ]

        if same_run and current_time < previous_time:

            raise ValueError(
                "Traffic snapshot is older "
                "than the previous journey"
            )

        previous_recommended_id = (
            previous_result.get(
                "recommended_route_id"
            )
        )

        # 2. Reevaluate every existing route.

        evaluated_routes = []

        for route in routes:

            evaluated = self.reevaluate_route(
                route=route,
                snapshot=snapshot,
            )

            evaluated_routes.append(evaluated)

        # 3. Rank routes using current congestion.

        recommendation = (
            route_recommendation_service.rank_routes(
                evaluated_routes
            )
        )

        current_recommended_id = recommendation[
            "recommended_route_id"
        ]

        # 4. Return updated journey information.

        result = {
            **previous_result,

            **recommendation,

            "run_id": snapshot["run_id"],

            "scenario": snapshot["scenario"],

            "network_id": snapshot["network_id"],

            "simulation_time": current_time,

            "snapshot_source": "live",

            "data_origin": snapshot["data_origin"],

            "acquisition_method":
                snapshot["acquisition_method"],

            "observation_scope":
                snapshot["observation_scope"],

            "previous_simulation_time":
                previous_time,

            "previous_recommended_route_id":
                previous_recommended_id,

            "recommendation_changed": (
                previous_recommended_id
                != current_recommended_id
            ),

            "reevaluation_method":
                "existing_routes",

            "pathfinding_executed": False,

            "reevaluation_time_ms": (
                time.perf_counter() - started_at
            ) * 1000,
        }

        return result

    def reevaluate_live(
        self,
        previous_result,
    ):

        snapshot = (
            live_traffic_snapshot_service.get_snapshot()
        )

        return self.reevaluate_with_snapshot(
            previous_result=previous_result,
            snapshot=snapshot,
        )


route_reevaluation_service = (
    RouteReevaluationService()
)