import heapq
import math

from app.core.routing_config import (
    DEFAULT_CONGESTION_PENALTY,
    UNKNOWN_CONGESTION_PENALTY,
)

from app.services.routing_network_service import (
    routing_network_service,
)


class PathfindingService:

    @staticmethod
    def calculate_cost(
        length_m,
        congestion,
        penalty,
    ):

        if not math.isfinite(length_m) or length_m < 0:
            raise ValueError("Invalid road length")

        if not math.isfinite(penalty) or penalty < 0:
            raise ValueError("Invalid congestion penalty")

        if congestion is None:
            congestion = UNKNOWN_CONGESTION_PENALTY

        if not math.isfinite(congestion):
            raise ValueError("Invalid congestion")

        if not 0 <= congestion <= 1:
            raise ValueError("Invalid congestion")

        return length_m * (
            1 + penalty * congestion
        )

    def find_path(
        self,
        adjacency,
        edge_lengths,
        congestion_by_edge,
        start_edge,
        end_edge,
        start_offset_m=0.0,
        end_offset_m=None,
        penalty=DEFAULT_CONGESTION_PENALTY,
    ):

        if start_edge not in edge_lengths:
            raise ValueError("Unknown departure edge")

        if end_edge not in edge_lengths:
            raise ValueError("Unknown destination edge")

        if not math.isfinite(penalty) or penalty < 0:
            raise ValueError("Invalid congestion penalty")

        start_length = edge_lengths[start_edge]
        end_length = edge_lengths[end_edge]

        if end_offset_m is None:
            end_offset_m = end_length

        if not 0 <= start_offset_m <= start_length:
            raise ValueError("Invalid departure offset")

        if not 0 <= end_offset_m <= end_length:
            raise ValueError("Invalid destination offset")

        # Virtual terminal state
        terminal = object()

        # Heap entries:
        # (cost, sequence, current edge)

        sequence = 0
        queue = []

        distances = {}
        previous = {}

        def edge_cost(edge_id, length):

            return self.calculate_cost(
                length_m=length,
                congestion=congestion_by_edge.get(
                    edge_id
                ),
                penalty=penalty,
            )

        def push(state, cost, parent):

            nonlocal sequence

            if cost >= distances.get(
                state, math.inf
            ):
                return

            distances[state] = cost
            previous[state] = parent

            sequence += 1

            heapq.heappush(
                queue,
                (cost, sequence, state),
            )

        # Special case: destination lies ahead
        # on the same directed road.

        if (
            start_edge == end_edge
            and end_offset_m >= start_offset_m
        ):

            direct_length = (
                end_offset_m - start_offset_m
            )

            return {
                "edge_ids": [start_edge],

                "segments": [{
                    "edge_id": start_edge,
                    "travelled_length_m": direct_length,
                }],

                "distance_m": direct_length,

                "path_cost": edge_cost(
                    start_edge,
                    direct_length,
                ),

                "penalty": penalty,
            }

        # The first edge is travelled only
        # from the departure offset to its end.

        first_length = (
            start_length - start_offset_m
        )

        push(
            start_edge,
            edge_cost(start_edge, first_length),
            None,
        )

        visited_count = 0

        while queue:

            current_cost, _, current = (
                heapq.heappop(queue)
            )

            # Ignore outdated queue entries

            if current_cost > distances[current]:
                continue

            # Destination reached

            if current is terminal:

                path = []
                state = previous[terminal]

                while state is not None:

                    path.append(state)
                    state = previous[state]

                path.reverse()

                # The terminal state represents
                # entering the destination edge.

                path.append(end_edge)

                segments = []

                for index, edge_id in enumerate(path):

                    if index == 0:

                        length = (
                            edge_lengths[edge_id]
                            - start_offset_m
                        )

                    elif index == len(path) - 1:

                        length = end_offset_m

                    else:

                        length = edge_lengths[edge_id]

                    segments.append({
                        "edge_id": edge_id,
                        "travelled_length_m": length,
                    })

                return {
                    "edge_ids": path,

                    "segments": segments,

                    "distance_m": sum(
                        segment["travelled_length_m"]
                        for segment in segments
                    ),

                    "path_cost": current_cost,

                    "penalty": penalty,

                    "visited_edges": visited_count,
                }

            visited_count += 1

            # Follow only valid directed connections

            for target in adjacency.get(current, ()):

                if target not in edge_lengths:
                    continue

                # Destination edge:
                # travel only to the selected offset.

                if target == end_edge:

                    push(
                        terminal,

                        current_cost + edge_cost(
                            target,
                            end_offset_m,
                        ),

                        current,
                    )

                    continue

                # Normal intermediate road

                new_cost = (
                    current_cost
                    + edge_cost(
                        target,
                        edge_lengths[target],
                    )
                )

                push(
                    target,
                    new_cost,
                    current,
                )

        # Destination is unreachable

        return None

    def find_network_path(
        self,
        start_candidate,
        end_candidate,
        snapshot,
        penalty=DEFAULT_CONGESTION_PENALTY,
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
            edge_id: traffic["congestion_index"]

            for edge_id, traffic
            in snapshot["traffic_by_edge"].items()
        }

        return self.find_path(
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

            penalty=penalty,
        )


pathfinding_service = PathfindingService()