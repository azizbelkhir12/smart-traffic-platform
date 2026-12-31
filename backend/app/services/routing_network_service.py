from functools import lru_cache
from threading import RLock
import sumolib
from app.core.routing_config import ROUTING_NETWORK_PATH


class RoutingNetworkService:
    def __init__(self):
        self._lock = RLock()
        self._network = None

    def get_network(self):
        with self._lock:
            if self._network is None:
                if not ROUTING_NETWORK_PATH.exists():
                    raise FileNotFoundError(f"Network not found: {ROUTING_NETWORK_PATH}")
                self._network = sumolib.net.readNet(
                    str(ROUTING_NETWORK_PATH), withInternal=False,
                    withConnections=True,
                )
            return self._network

    @lru_cache(maxsize=1)
    def get_passenger_edges(self):
        return {edge.getID(): edge for edge in self.get_network().getEdges()
                if edge.allows("passenger")}

    @lru_cache(maxsize=1)
    def get_adjacency(self):
        edges = self.get_passenger_edges()
        return {edge_id: tuple(target.getID()
                    for target, connections in edge.getOutgoing().items()
                    if target.getID() in edges and any(
                        c.getFromLane().allows("passenger") and
                        c.getToLane().allows("passenger") for c in connections))
                for edge_id, edge in edges.items()}

    @lru_cache(maxsize=1)
    def get_edge_lengths(self):
        return {edge_id: edge.getLength() for edge_id, edge in self.get_passenger_edges().items()}

    def warmup(self):
        network = self.get_network()
        edges = self.get_passenger_edges()
        adjacency = self.get_adjacency()
        lengths = self.get_edge_lengths()
        x, y = network.convertLonLat2XY(10.1610, 36.8002)
        network.getNeighboringLanes(x, y, 50.0, includeJunctions=False)
        return {"network_edges": len(edges), "adjacency_edges": len(adjacency),
                "edge_lengths": len(lengths),
                "directed_connections": sum(map(len, adjacency.values())), "status": "ready"}


routing_network_service = RoutingNetworkService()
