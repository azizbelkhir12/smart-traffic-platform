import math

from app.core.routing_config import (
    MIN_ROUTE_COVERAGE_PERCENTAGE,
)

from app.services.congestion_service import (
    get_congestion_level,
)


class RouteCongestionService:

    def calculate(self, matching_result):

        total_length = float(
            matching_result["route_length_m"]
        )

        segments = matching_result["matched_segments"]

        if not math.isfinite(total_length) or total_length <= 0:
            raise ValueError("Invalid route length")

        matched_length = 0.0
        weighted_congestion = 0.0

        congested_length = 0.0
        maximum_congestion = None

        distribution = {
            "free": 0.0,
            "moderate": 0.0,
            "heavy": 0.0,
            "severe": 0.0,
        }

        for segment in segments:

            length = float(
                segment["matched_length_m"]
            )

            congestion = float(
                segment["congestion_index"]
            )

            if not math.isfinite(length) or length <= 0:
                raise ValueError("Invalid matched length")

            if not 0 <= congestion <= 1:
                raise ValueError("Invalid congestion index")

            matched_length += length

            weighted_congestion += (
                length * congestion
            )

            level = get_congestion_level(
                congestion
            )

            distribution[level] += length

            if congestion >= 0.25:
                congested_length += length

            if maximum_congestion is None:
                maximum_congestion = congestion

            else:
                maximum_congestion = max(
                    maximum_congestion,
                    congestion,
                )

        if matched_length > total_length + 1e-6:
            raise ValueError(
                "Matched length exceeds route length"
            )

        unmatched_length = max(
            0.0,
            total_length - matched_length,
        )

        coverage = min(
            100.0,
            matched_length / total_length * 100,
        )

        if matched_length > 0:

            congestion_score = (
                weighted_congestion / matched_length
            )

            congestion_level = get_congestion_level(
                congestion_score
            )

        else:

            congestion_score = None

            congestion_level = "unavailable"

        lower_bound = (
            weighted_congestion / total_length
        )

        upper_bound = min(
            1.0,
            (
                weighted_congestion
                + unmatched_length
            ) / total_length,
        )

        eligible = (
            congestion_score is not None
            and coverage >= MIN_ROUTE_COVERAGE_PERCENTAGE
        )

        if congestion_score is None:
            status = "unavailable"

        elif not eligible:
            status = "insufficient_coverage"

        else:
            status = "available"

        return {
            "route_id": matching_result["route_id"],

            "congestion_score": congestion_score,

            "congestion_level": congestion_level,

            "congestion_lower_bound": lower_bound,

            "congestion_upper_bound": upper_bound,

            "maximum_segment_congestion":
                maximum_congestion,

            "route_length_m": total_length,

            "matched_length_m": matched_length,

            "unmatched_length_m": unmatched_length,

            "coverage_percentage": coverage,

            "congested_length_m": congested_length,

            "congestion_distribution_m": {
                **distribution,
                "unavailable": unmatched_length,
            },

            "eligible_for_recommendation": eligible,

            "status": status,
        }


route_congestion_service = RouteCongestionService()