import math

from app.core.routing_config import (
    MIN_ESTIMATION_SPEED_KMH,
)

from app.services.routing_network_service import (
    routing_network_service,
)


class TravelDurationService:

    @staticmethod
    def valid_speed(speed):

        return (
            speed is not None
            and math.isfinite(speed)
            and speed > 0
        )

    def estimate_segment(
        self,
        travelled_length_m,
        reference_speed_kmh,
        observation=None,
    ):

        if (
            not math.isfinite(travelled_length_m)
            or travelled_length_m < 0
        ):
            raise ValueError(
                "Invalid travelled distance"
            )

        if not self.valid_speed(
            reference_speed_kmh
        ):
            raise ValueError(
                "Invalid reference speed"
            )

        effective_speed = reference_speed_kmh

        speed_source = "reference_fallback"

        minimum_speed_applied = False

        if observation is not None:

            vehicle_count = observation.get(
                "vehicle_count"
            )

            observed_speed = observation.get(
                "average_speed_kmh"
            )

            if vehicle_count == 0:

                speed_source = (
                    "reference_empty_road"
                )

            elif (
                vehicle_count is not None
                and vehicle_count > 0
                and observed_speed is not None
                and math.isfinite(observed_speed)
                and observed_speed >= 0
            ):

                effective_speed = min(
                    reference_speed_kmh,

                    max(
                        observed_speed,
                        MIN_ESTIMATION_SPEED_KMH,
                    ),
                )

                minimum_speed_applied = (
                    effective_speed > observed_speed
                )

                speed_source = "observed"

        duration_seconds = (
            travelled_length_m
            * 3.6
            / effective_speed
        )

        return {
            "travelled_length_m":
                travelled_length_m,

            "reference_speed_kmh":
                reference_speed_kmh,

            "effective_speed_kmh":
                effective_speed,

            "speed_source":
                speed_source,

            "minimum_speed_applied":
                minimum_speed_applied,

            "duration_seconds":
                duration_seconds,
        }

    def estimate_route(
        self,
        route,
        snapshot,
    ):

        edges = (
            routing_network_service
            .get_passenger_edges()
        )

        traffic_by_edge = snapshot[
            "traffic_by_edge"
        ]

        segment_estimates = []

        total_duration = 0.0

        free_flow_duration = 0.0

        total_distance = 0.0

        observed_distance = 0.0

        empty_road_distance = 0.0

        fallback_distance = 0.0

        minimum_speed_distance = 0.0

        for segment in route["segments"]:

            edge_id = segment["edge_id"]

            travelled_length = segment[
                "travelled_length_m"
            ]

            if travelled_length < 0:

                raise ValueError(
                    "Negative travelled distance"
                )

            if travelled_length == 0:

                continue

            edge = edges[edge_id]

            observation = traffic_by_edge.get(
                edge_id
            )

            reference_speed = (
                edge.getSpeed() * 3.6
            )

            if observation is not None:

                stored_speed = observation.get(
                    "reference_speed_kmh"
                )

                if self.valid_speed(stored_speed):

                    reference_speed = stored_speed

            estimate = self.estimate_segment(
                travelled_length_m=travelled_length,

                reference_speed_kmh=reference_speed,

                observation=observation,
            )

            total_duration += estimate[
                "duration_seconds"
            ]

            free_flow_duration += (
                travelled_length
                * 3.6
                / reference_speed
            )

            total_distance += travelled_length

            source = estimate["speed_source"]

            if source == "observed":

                observed_distance += travelled_length

            elif source == "reference_empty_road":

                empty_road_distance += travelled_length

            else:

                fallback_distance += travelled_length

            if estimate["minimum_speed_applied"]:

                minimum_speed_distance += (
                    travelled_length
                )

            segment_estimates.append({
                "edge_id": edge_id,
                **estimate,
            })

        if total_distance <= 0:

            raise ValueError(
                "Route has no travelled distance"
            )

        if not math.isclose(
            total_distance,
            route["distance_m"],
            rel_tol=1e-9,
            abs_tol=1e-6,
        ):

            raise ValueError(
                "Route distance mismatch"
            )

        average_speed = (
            total_distance * 3.6
            / total_duration
        )

        estimated_delay = max(
            0.0,

            total_duration
            - free_flow_duration,
        )

        return {
            "duration": total_duration / 60,

            "duration_seconds": total_duration,

            "free_flow_duration_seconds":
                free_flow_duration,

            "estimated_delay_seconds":
                estimated_delay,

            "estimated_average_speed_kmh":
                average_speed,

            "observed_speed_coverage_percentage":
                observed_distance
                / total_distance * 100,

            "empty_road_percentage":
                empty_road_distance
                / total_distance * 100,

            "fallback_speed_percentage":
                fallback_distance
                / total_distance * 100,

            "minimum_speed_percentage":
                minimum_speed_distance
                / total_distance * 100,

            "duration_method":
                "snapshot_edge_speed_estimation",

            "duration_is_estimated": True,

            "segment_duration_estimates":
                segment_estimates,
        }

    def enrich_recommendation(
        self,
        result,
        snapshot,
    ):

        if not result["routes"]:

            return result

        if (
            result["run_id"] != snapshot["run_id"]
            or result["simulation_time"]
            != snapshot["simulation_time"]
        ):

            raise ValueError(
                "Traffic snapshot mismatch"
            )

        routes = []

        for route in result["routes"]:

            estimate = self.estimate_route(
                route=route,

                snapshot=snapshot,
            )

            routes.append({
                **route,
                **estimate,
            })

        return {
            **result,

            "routes": routes,
        }


travel_duration_service = (
    TravelDurationService()
)