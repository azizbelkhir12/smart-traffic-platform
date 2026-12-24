import math

from app.core.routing_config import (
    ALTERNATIVE_CONGESTION_PENALTIES,
    MAX_ALTERNATIVE_ROUTES,
    MAX_ROAD_EXCLUSION_ATTEMPTS,
    MAX_ROUTE_DETOUR_RATIO,
)

from app.services.routing_network_service import (
    routing_network_service,
)

from app.services.pathfinding_service import (
    pathfinding_service,
)

from app.services.route_congestion_service import (
    route_congestion_service,
)


class FilteredAdjacency:

    def __init__(self, adjacency, excluded_edges):

        self.adjacency = adjacency
        self.excluded_edges = set(excluded_edges)

    def get(self, edge_id, default=()):

        if edge_id in self.excluded_edges:
            return ()

        return tuple(
            target
            for target in self.adjacency.get(
                edge_id, default
            )
            if target not in self.excluded_edges
        )


class AlternativeRouteService:

    @staticmethod
    def select_exclusion_edges(
        path,
        max_attempts,
    ):

        # Never exclude departure or destination.

        protected = {
            path["edge_ids"][0],
            path["edge_ids"][-1],
        }

        intermediate = list(dict.fromkeys(
            edge_id
            for edge_id in path["edge_ids"][1:-1]
            if edge_id not in protected
        ))

        if len(intermediate) <= max_attempts:
            return intermediate

        if max_attempts == 1:
            return [
                intermediate[len(intermediate) // 2]
            ]

        # Distribute exclusions across the route.

        indices = [
            round(
                index * (len(intermediate) - 1)
                / (max_attempts - 1)
            )
            for index in range(max_attempts)
        ]

        return [
            intermediate[index]
            for index in indices
        ]

    @staticmethod
    def evaluate_path(
        path,
        congestion_by_edge,
        route_id,
    ):

        matched_segments = []

        for segment in path["segments"]:

            edge_id = segment["edge_id"]

            length = segment["travelled_length_m"]

            if length <= 0:
                continue

            congestion = congestion_by_edge.get(
                edge_id
            )

            if congestion is None:
                continue

            matched_segments.append({
                "edge_id": edge_id,
                "matched_length_m": length,
                "congestion_index": congestion,
            })

        return route_congestion_service.calculate({
            "route_id": route_id,
            "route_length_m": path["distance_m"],
            "matched_segments": matched_segments,
        })

    def generate_paths(
        self,
        adjacency,
        edge_lengths,
        congestion_by_edge,
        start_edge,
        end_edge,
        start_offset_m=0.0,
        end_offset_m=None,
        penalties=ALTERNATIVE_CONGESTION_PENALTIES,
        max_routes=MAX_ALTERNATIVE_ROUTES,
        max_exclusion_attempts=(
            MAX_ROAD_EXCLUSION_ATTEMPTS
        ),
        max_detour_ratio=MAX_ROUTE_DETOUR_RATIO,
    ):

        if max_routes < 1:
            raise ValueError(
                "Invalid maximum route count"
            )

        if max_exclusion_attempts < 0:
            raise ValueError(
                "Invalid exclusion attempt count"
            )

        if (
            not math.isfinite(max_detour_ratio)
            or max_detour_ratio < 1
        ):
            raise ValueError(
                "Invalid maximum detour ratio"
            )

        # Common pathfinding parameters

        parameters = {
            "edge_lengths": edge_lengths,
            "congestion_by_edge": congestion_by_edge,
            "start_edge": start_edge,
            "end_edge": end_edge,
            "start_offset_m": start_offset_m,
            "end_offset_m": end_offset_m,
        }

        # Step 1: Calculate the shortest route.

        baseline = pathfinding_service.find_path(
            adjacency=adjacency,
            penalty=0,
            **parameters,
        )

        if baseline is None:

            return {
                "status": "unreachable",
                "routes": [],
                "route_count": 0,
                "shortest_distance_m": None,
                "maximum_distance_m": None,
            }

        if baseline["distance_m"] <= 0:

            return {
                "status": "same_location",
                "routes": [],
                "route_count": 0,
                "shortest_distance_m": 0,
                "maximum_distance_m": 0,
            }

        shortest_distance = baseline["distance_m"]

        maximum_distance = (
            shortest_distance * max_detour_ratio
        )

        candidates = []
        signatures = set()

        statistics = {
            "search_attempts": 1,
            "duplicates": 0,
            "excessive_detours": 0,
            "unreachable_paths": 0,
            "cyclic_paths": 0,
        }

        def add_candidate(
            path,
            method,
            excluded_edge=None,
        ):

            if path is None:

                statistics[
                    "unreachable_paths"
                ] += 1

                return False

            signature = tuple(path["edge_ids"])

            if signature in signatures:

                statistics["duplicates"] += 1

                return False

            # Avoid unnecessary cycles.
            # A repeated first/last edge is allowed
            # when the destination is behind the
            # departure on the same directed road.

            unique_sequence = signature

            if (
                start_edge == end_edge
                and len(signature) > 1
                and signature[0] == signature[-1]
            ):
                unique_sequence = signature[:-1]

            if len(set(unique_sequence)) != len(
                unique_sequence
            ):

                statistics["cyclic_paths"] += 1

                return False

            if (
                path["distance_m"]
                > maximum_distance + 1e-6
            ):

                statistics[
                    "excessive_detours"
                ] += 1

                return False

            signatures.add(signature)

            candidates.append({
                **path,

                "generation_method": method,

                "excluded_edge": excluded_edge,

                "detour_ratio": (
                    path["distance_m"]
                    / shortest_distance
                ),
            })

            return True

        add_candidate(
            baseline,
            method="shortest_distance",
        )

        # Step 2: Vary congestion penalties.

        for penalty in penalties:

            if penalty == 0:
                continue

            statistics["search_attempts"] += 1

            path = pathfinding_service.find_path(
                adjacency=adjacency,
                penalty=penalty,
                **parameters,
            )

            add_candidate(
                path,
                method="congestion_penalty",
            )

        # Step 3: Exclude selected roads temporarily.

        exclusion_edges = self.select_exclusion_edges(
            baseline,
            max_exclusion_attempts,
        ) if max_exclusion_attempts > 0 else []

        for excluded_edge in exclusion_edges:

            filtered_adjacency = FilteredAdjacency(
                adjacency=adjacency,
                excluded_edges={excluded_edge},
            )

            statistics["search_attempts"] += 1

            path = pathfinding_service.find_path(
                adjacency=filtered_adjacency,
                penalty=5.0,
                **parameters,
            )

            add_candidate(
                path,
                method="road_exclusion",
                excluded_edge=excluded_edge,
            )

        # Step 4: Evaluate congestion for every
        # accepted candidate.

        evaluated = []

        for route_id, candidate in enumerate(
            candidates
        ):

            traffic = self.evaluate_path(
                path=candidate,
                congestion_by_edge=congestion_by_edge,
                route_id=route_id,
            )

            evaluated.append({
                **candidate,
                "route_id": route_id,
                "traffic": traffic,
            })

        # Step 5: Preserve the shortest-distance
        # baseline and retain the best alternatives.

        def congestion_key(route):

            traffic = route["traffic"]

            score = traffic["congestion_score"]

            return (
                not traffic[
                    "eligible_for_recommendation"
                ],

                score if score is not None
                else math.inf,

                route["distance_m"],
            )

        baseline_route = next(
            (
                route
                for route in evaluated
                if route["generation_method"]
                == "shortest_distance"
            ),
            None,
        )

        alternatives = sorted(
            [
                route
                for route in evaluated
                if route is not baseline_route
            ],
            key=congestion_key,
        )

        selected = []

        if baseline_route is not None:
            selected.append(baseline_route)

        selected.extend(
            alternatives[:max_routes - len(selected)]
        )

        # Assign stable identifiers for the response.

        for route_id, route in enumerate(selected):

            route["route_id"] = route_id

            route["traffic"]["route_id"] = route_id

        return {
            "status": (
                "multiple_routes"
                if len(selected) > 1
                else "single_route"
            ),

            "shortest_distance_m": shortest_distance,

            "maximum_distance_m": maximum_distance,

            "max_detour_ratio": max_detour_ratio,

            "candidate_count": len(evaluated),

            "route_count": len(selected),

            "statistics": statistics,

            "routes": selected,
        }

    def generate_network_routes(
        self,
        start_candidate,
        end_candidate,
        snapshot,
        **options,
    ):

        edges = (
            routing_network_service.get_passenger_edges()
        )

        adjacency = (
            routing_network_service.get_adjacency()
        )

        edge_lengths = {
            edge_id: edge.getLength()
            for edge_id, edge in edges.items()
        }

        congestion_by_edge = {
            edge_id: observation["congestion_index"]

            for edge_id, observation
            in snapshot["traffic_by_edge"].items()
        }

        result = self.generate_paths(
            adjacency=adjacency,

            edge_lengths=edge_lengths,

            congestion_by_edge=congestion_by_edge,

            start_edge=start_candidate["edge_id"],

            end_edge=end_candidate["edge_id"],

            start_offset_m=start_candidate[
                "edge_offset_m"
            ],

            end_offset_m=end_candidate[
                "edge_offset_m"
            ],

            **options,
        )

        return {
            **result,

            "run_id": snapshot["run_id"],

            "scenario": snapshot["scenario"],

            "simulation_time":
                snapshot["simulation_time"],

            "data_origin": snapshot["data_origin"],

            "acquisition_method":
                snapshot["acquisition_method"],

            "observation_scope":
                snapshot["observation_scope"],
        }


alternative_route_service = AlternativeRouteService()