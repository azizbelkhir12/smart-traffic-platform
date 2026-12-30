from functools import lru_cache

import sumolib

from app.core.routing_config import ROUTING_NETWORK_PATH


class RoutingNetworkService:

    @lru_cache(maxsize=1)
    def get_network(self):

        if not ROUTING_NETWORK_PATH.exists():

            raise FileNotFoundError(
                f"Network not found: {ROUTING_NETWORK_PATH}"
            )

        return sumolib.net.readNet(
            str(ROUTING_NETWORK_PATH),
            withInternal=False,
            withConnections=True,
        )

    @lru_cache(maxsize=1)
    def get_passenger_edges(self):

        network = self.get_network()

        return {
            edge.getID(): edge

            for edge in network.getEdges()

            if edge.allows("passenger")
        }

    @lru_cache(maxsize=1)
    def get_adjacency(self):

        edges = self.get_passenger_edges()

        adjacency = {}

        for edge_id, edge in edges.items():

            targets = []

            for target, connections in (
                edge.getOutgoing().items()
            ):

                target_id = target.getID()

                if target_id not in edges:
                    continue

                allowed = any(
                    connection.getFromLane().allows(
                        "passenger"
                    )
                    and connection.getToLane().allows(
                        "passenger"
                    )

                    for connection in connections
                )

                if allowed:

                    targets.append(target_id)

            adjacency[edge_id] = tuple(targets)

        return adjacency

    @lru_cache(maxsize=1)
    def get_edge_lengths(self):

        return {
            edge_id: edge.getLength()

            for edge_id, edge in (
                self.get_passenger_edges().items()
            )
        }

    def warmup(self):

        network = self.get_network()

        edges = self.get_passenger_edges()

        adjacency = self.get_adjacency()

        lengths = self.get_edge_lengths()

        # Trigger SUMO's lazy spatial index.

        x, y = network.convertLonLat2XY(
            10.1610,
            36.8002,
        )

        network.getNeighboringLanes(
            x,
            y,
            50.0,
            includeJunctions=False,
        )

        return {
            "network_edges": len(edges),

            "adjacency_edges": len(adjacency),

            "edge_lengths": len(lengths),

            "directed_connections": sum(
                len(targets)
                for targets in adjacency.values()
            ),

            "status": "ready",
        }


routing_network_service = RoutingNetworkService()
