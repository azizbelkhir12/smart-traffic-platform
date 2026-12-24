import math
import time

from app.services.road_snapping_service import (
    road_snapping_service,
)

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.pathfinding_service import (
    pathfinding_service,
)

from app.services.alternative_route_service import (
    alternative_route_service,
)

from app.services.route_recommendation_service import (
    route_recommendation_service,
)


class JourneyPlanningService:

    @staticmethod
    def empty_result(status, reason, **metadata):

        return {
            **metadata,
            "routing_engine": "sumo",
            "ranking_criterion": "congestion",
            "route_count": 0,
            "eligible_route_count": 0,
            "recommended_route_id": None,
            "preferred_route_id": None,
            "equally_congested_route_ids": [],
            "recommendation_status": status,
            "recommendation_reason": reason,
            "routes": [],
        }

    def select_candidate_pair(
        self,
        start,
        end,
        snapshot,
    ):

        pairs = [
            (start_candidate, end_candidate)

            for start_candidate in start["candidates"]

            for end_candidate in end["candidates"]
        ]

        # Prioritize geographic proximity.
        # Do not choose a distant road merely
        # because its congestion is lower.

        pairs.sort(
            key=lambda pair: (
                pair[0]["distance_m"]
                + pair[1]["distance_m"],

                max(
                    pair[0]["distance_m"],
                    pair[1]["distance_m"],
                ),

                pair[0]["edge_id"],
                pair[1]["edge_id"],
            )
        )

        attempts = 0

        for start_candidate, end_candidate in pairs:

            attempts += 1

            path = pathfinding_service.find_network_path(
                start_candidate=start_candidate,

                end_candidate=end_candidate,

                snapshot=snapshot,

                penalty=0,
            )

            if path is None:
                continue

            if path["distance_m"] <= 0:
                continue

            return {
                "start_candidate": start_candidate,
                "end_candidate": end_candidate,
                "baseline": path,
                "attempts": attempts,
            }

        return None

    def plan_with_snapshot(
        self,
        start_lat,
        start_lng,
        end_lat,
        end_lng,
        snapshot,
    ):

        started_at = time.perf_counter()

        timings = {}

        metadata = {
            "run_id": snapshot["run_id"],
            "scenario": snapshot["scenario"],
            "simulation_time": snapshot["simulation_time"],
            "data_origin": snapshot["data_origin"],
            "acquisition_method": snapshot["acquisition_method"],
            "observation_scope": snapshot["observation_scope"],
        }

        coordinates = (
            start_lat,
            start_lng,
            end_lat,
            end_lng,
        )

        if not all(
            math.isfinite(value)
            for value in coordinates
        ):
            raise ValueError("Invalid GPS coordinates")

        if not (
            -90 <= start_lat <= 90
            and -90 <= end_lat <= 90
            and -180 <= start_lng <= 180
            and -180 <= end_lng <= 180
        ):
            raise ValueError("Invalid GPS coordinates")

        # Step 1: Identical locations.

        if (
            start_lat == end_lat
            and start_lng == end_lng
        ):

            return self.empty_result(
                "same_location",
                "Departure and destination are identical",
                **metadata,
            )

        # Step 2: Snap GPS coordinates.

        stage_started = time.perf_counter()

        start = road_snapping_service.snap_adaptive(
            latitude=start_lat,
            longitude=start_lng,
        )

        end = road_snapping_service.snap_adaptive(
            latitude=end_lat,
            longitude=end_lng,
        )

        timings["road_snapping_ms"] = (
            time.perf_counter() - stage_started
        ) * 1000

        metadata.update({
            "departure": start,
            "destination": end,
        })

        if not start["candidates"]:

            return self.empty_result(
                "departure_unavailable",
                "No accessible departure road",
                **metadata,
                timings_ms=timings,
            )

        if not end["candidates"]:

            return self.empty_result(
                "destination_unavailable",
                "No accessible destination road",
                **metadata,
                timings_ms=timings,
            )

        # Step 3: Find reachable candidate pair.

        stage_started = time.perf_counter()

        selected = self.select_candidate_pair(
            start=start,
            end=end,
            snapshot=snapshot,
        )

        timings["candidate_selection_ms"] = (
            time.perf_counter() - stage_started
        ) * 1000

        if selected is None:

            return self.empty_result(
                "unreachable",
                "No reachable departure and destination pair",
                **metadata,
                timings_ms=timings,
            )

        start_candidate = selected["start_candidate"]

        end_candidate = selected["end_candidate"]

        # Step 4: Generate alternative routes.

        stage_started = time.perf_counter()

        generation_result = (
            alternative_route_service
            .generate_network_routes(
                start_candidate=start_candidate,

                end_candidate=end_candidate,

                snapshot=snapshot,
            )
        )

        timings["alternative_generation_ms"] = (
            time.perf_counter() - stage_started
        ) * 1000

        # Step 5: Rank by congestion.

        stage_started = time.perf_counter()

        recommendation = (
            route_recommendation_service
            .recommend_network_routes(
                generation_result
            )
        )

        timings["recommendation_ms"] = (
            time.perf_counter() - stage_started
        ) * 1000

        timings["planning_total_ms"] = (
            time.perf_counter() - started_at
        ) * 1000

        return {
            **recommendation,

            "departure": start,

            "destination": end,

            "selected_departure": start_candidate,

            "selected_destination": end_candidate,

            "candidate_pair_attempts":
                selected["attempts"],

            "timings_ms": timings,
        }

    def plan_journey(
        self,
        db,
        start_lat,
        start_lng,
        end_lat,
        end_lng,
        run_id,
        simulation_time,
    ):

        started_at = time.perf_counter()

        snapshot_started = time.perf_counter()

        snapshot = (
            congestion_snapshot_service.load_snapshot(
                db=db,
                run_id=run_id,
                simulation_time=simulation_time,
            )
        )

        snapshot_elapsed = (
            time.perf_counter() - snapshot_started
        ) * 1000

        result = self.plan_with_snapshot(
            start_lat=start_lat,
            start_lng=start_lng,
            end_lat=end_lat,
            end_lng=end_lng,
            snapshot=snapshot,
        )

        timings = result.setdefault(
            "timings_ms", {}
        )

        timings["snapshot_loading_ms"] = (
            snapshot_elapsed
        )

        timings["request_total_ms"] = (
            time.perf_counter() - started_at
        ) * 1000

        return result


journey_planning_service = JourneyPlanningService()