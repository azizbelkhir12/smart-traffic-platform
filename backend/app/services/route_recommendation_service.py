import math

from app.services.route_matching_service import (
    route_matching_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
)


class RouteRecommendationService:

    EPSILON = 1e-9

    @staticmethod
    def get_distance_m(route):

        if "distance_m" in route:
            return float(route["distance_m"])

        if "distance" in route:
            return float(route["distance"]) * 1000

        return math.inf

    def has_complete_coverage(self, route):

        return math.isclose(
            route["traffic"]["coverage_percentage"],
            100.0,
            rel_tol=0.0,
            abs_tol=1e-6,
        )

    def rank_routes(self, routes):

        if not routes:
            raise ValueError("No routes available")

        evaluated = [
            {
                **route,
                "rank": None,
                "recommended": False,
            }
            for route in routes
        ]

        route_ids = [
            route["id"]
            for route in evaluated
        ]

        if len(route_ids) != len(set(route_ids)):
            raise ValueError("Duplicate route identifiers")

        eligible = [
            route
            for route in evaluated
            if route["traffic"][
                "eligible_for_recommendation"
            ]
        ]

        # Congestion remains the primary criterion.
        # Distance only breaks equal observed scores.

        eligible.sort(
            key=lambda route: (
                route["traffic"]["congestion_score"],
                self.get_distance_m(route),
            )
        )

        for index, route in enumerate(eligible):

            route["rank"] = index + 1

        unavailable = [
            route
            for route in evaluated
            if not route["traffic"][
                "eligible_for_recommendation"
            ]
        ]

        ordered_routes = eligible + unavailable

        result = {
            "ranking_criterion": "congestion",

            "tie_breaker": "distance",

            "route_count": len(evaluated),

            "eligible_route_count": len(eligible),

            "recommended_route_id": None,

            "preferred_route_id": None,

            "equally_congested_route_ids": [],

            "recommendation_status": None,

            "recommendation_reason": None,

            "routes": ordered_routes,
        }

        # No eligible itinerary.

        if not eligible:

            result["recommendation_status"] = (
                "insufficient_data"
            )

            result["recommendation_reason"] = (
                "No route has sufficient traffic coverage"
            )

            return result

        best = eligible[0]

        result["preferred_route_id"] = best["id"]

        # Single itinerary.

        if len(evaluated) == 1:

            result["recommendation_status"] = (
                "single_route"
            )

            result["recommendation_reason"] = (
                "Only one itinerary is available"
            )

            return result

        best_upper = best["traffic"][
            "congestion_upper_bound"
        ]

        competitors = [
            route
            for route in evaluated
            if route["id"] != best["id"]
        ]

        # Case 1:
        # One route is demonstrably less congested.

        confirmed = all(
            best_upper + self.EPSILON
            < route["traffic"][
                "congestion_lower_bound"
            ]
            for route in competitors
        )

        if confirmed:

            best["recommended"] = True

            result["recommended_route_id"] = (
                best["id"]
            )

            result["recommendation_status"] = (
                "confirmed"
            )

            result["recommendation_reason"] = (
                "Lowest congestion across all "
                "candidate routes, accounting "
                "for missing traffic coverage"
            )

            return result

        # Case 2:
        # Multiple routes have equal congestion
        # and complete traffic coverage.

        best_score = best["traffic"][
            "congestion_score"
        ]

        tied_routes = [
            route
            for route in eligible

            if self.has_complete_coverage(route)

            and route["traffic"][
                "congestion_score"
            ] == best_score
        ]

        tied_ids = {
            route["id"]
            for route in tied_routes
        }

        remaining_competitors = [
            route
            for route in evaluated
            if route["id"] not in tied_ids
        ]

        if (
            len(tied_routes) > 1

            and self.has_complete_coverage(best)

            and all(
                best_upper + self.EPSILON
                < route["traffic"][
                    "congestion_lower_bound"
                ]

                for route in remaining_competitors
            )
        ):

            tied_routes.sort(
                key=self.get_distance_m
            )

            winner = tied_routes[0]

            winner_distance = self.get_distance_m(
                winner
            )

            result["equally_congested_route_ids"] = [
                route["id"]
                for route in tied_routes
            ]

            result["preferred_route_id"] = (
                winner["id"]
            )

            # Distance must establish a unique winner.

            unique_shorter_route = (
                math.isfinite(winner_distance)

                and all(
                    winner_distance + self.EPSILON
                    < self.get_distance_m(route)

                    for route in tied_routes[1:]
                )
            )

            if unique_shorter_route:

                winner["recommended"] = True

                result["recommended_route_id"] = (
                    winner["id"]
                )

                result["recommendation_status"] = (
                    "confirmed_tie"
                )

                result["recommendation_reason"] = (
                    "Multiple routes have the same "
                    "minimum congestion. The shortest "
                    "among them is recommended."
                )

                return result

            result["recommendation_status"] = (
                "uncertain"
            )

            result["recommendation_reason"] = (
                "Multiple routes have equal congestion "
                "and no unique shorter route"
            )

            return result

        # Case 3:
        # Missing traffic data prevents confirmation.

        result["recommendation_status"] = (
            "uncertain"
        )

        result["recommendation_reason"] = (
            "Lowest observed congestion, "
            "but available traffic data "
            "cannot establish a unique winner"
        )

        return result

    def recommend_simulation_routes(
        self,
        db,
        routes,
        run_id,
        simulation_time: float,
    ):

        # Existing OSRM recommendation.
        # Preserved for backward compatibility.

        evaluated = []

        for route in routes:

            matching = (
                route_matching_service
                .match_simulation_route(
                    db=db,
                    route=route,
                    run_id=run_id,
                    simulation_time=simulation_time,
                )
            )

            congestion = (
                route_congestion_service.calculate(
                    matching
                )
            )

            evaluated.append({
                **route,

                "traffic": congestion,

                "matched_segments":
                    matching["matched_segments"],
            })

        result = self.rank_routes(evaluated)

        return {
            "run_id": str(run_id),

            "simulation_time": simulation_time,

            "data_origin": "simulated",

            "acquisition_method": "traci",

            **result,
        }

    def recommend_network_routes(
        self,
        generation_result,
    ):

        # New native SUMO recommendation.
        # No spatial matching is required.

        routes = generation_result["routes"]

        metadata = {
            "routing_engine": "sumo",

            "run_id": generation_result.get(
                "run_id"
            ),

            "scenario": generation_result.get(
                "scenario"
            ),

            "simulation_time": generation_result.get(
                "simulation_time"
            ),

            "data_origin": generation_result.get(
                "data_origin"
            ),

            "acquisition_method": generation_result.get(
                "acquisition_method"
            ),

            "observation_scope": generation_result.get(
                "observation_scope"
            ),

            "generation_status": generation_result[
                "status"
            ],

            "shortest_distance_m": generation_result.get(
                "shortest_distance_m"
            ),

            "maximum_distance_m": generation_result.get(
                "maximum_distance_m"
            ),

            "candidate_count": generation_result.get(
                "candidate_count", 0
            ),

            "generation_statistics": generation_result.get(
                "statistics", {}
            ),
        }

        if not routes:

            return {
                **metadata,

                "ranking_criterion": "congestion",

                "tie_breaker": "distance",

                "route_count": 0,

                "eligible_route_count": 0,

                "recommended_route_id": None,

                "preferred_route_id": None,

                "equally_congested_route_ids": [],

                "recommendation_status": "no_route",

                "recommendation_reason": (
                    "No acceptable itinerary was generated"
                ),

                "routes": [],
            }

        evaluated = []

        for route in routes:

            # Normalize SUMO routes to the existing
            # recommendation interface.

            evaluated.append({
                **route,

                "id": route["route_id"],

                "distance": (
                    route["distance_m"] / 1000
                ),

                "duration": None,

                "traffic": route["traffic"],
            })

        result = self.rank_routes(evaluated)

        return {
            **metadata,
            **result,
        }


route_recommendation_service = (
    RouteRecommendationService()
)