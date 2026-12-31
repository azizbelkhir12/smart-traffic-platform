import sumolib
from pathlib import Path
from app.core.routing_config import ROUTING_NETWORK_PATH
from app.services.routing_network_service import routing_network_service
import traci.constants as tc

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level
)


class TrafficCollector:

    def __init__(self, connection, network_path):

        self.connection = connection

        if Path(network_path).resolve() == ROUTING_NETWORK_PATH.resolve():
            self.net = routing_network_service.get_network()
        else:
            self.net = sumolib.net.readNet(str(network_path))

        self.edges = {}

        self.initialize_edges()

    def initialize_edges(self):

        for edge in self.net.getEdges():

            edge_id = edge.getID()

            if edge_id.startswith(":"):
                continue

            if not edge.allows("passenger"):
                continue

            coordinates = [
                list(self.net.convertXY2LonLat(x, y))
                for x, y in edge.getShape()
            ]

            self.edges[edge_id] = {
                "reference_speed": edge.getSpeed(),
                "length": edge.getLength(),
                "geometry": {
                    "type": "LineString",
                    "coordinates": coordinates
                }
            }

            self.connection.edge.subscribe(
                edge_id,
                (
                    tc.LAST_STEP_VEHICLE_NUMBER,
                    tc.LAST_STEP_MEAN_SPEED,
                    tc.LAST_STEP_OCCUPANCY,
                    tc.LAST_STEP_VEHICLE_HALTING_NUMBER
                )
            )

        print(
            f"Subscribed road segments: "
            f"{len(self.edges)}"
        )

    def get_network(self):

        return [
            {
                "type": "Feature",
                "geometry": edge["geometry"],
                "properties": {
                    "edge_id": edge_id,
                    "length_m": round(edge["length"], 2),
                    "reference_speed_kmh": round(
                        edge["reference_speed"] * 3.6, 2
                    )
                }
            }
            for edge_id, edge in self.edges.items()
        ]

    def collect(self, simulation_time):

        results = (
            self.connection.edge.getAllSubscriptionResults()
            or {}
        )

        observations = []

        for edge_id, values in results.items():

            if edge_id not in self.edges:
                continue

            count = values[tc.LAST_STEP_VEHICLE_NUMBER]

            speed = max(
                0.0,
                values[tc.LAST_STEP_MEAN_SPEED]
            )

            occupancy = values[tc.LAST_STEP_OCCUPANCY]

            stopped = values[
                tc.LAST_STEP_VEHICLE_HALTING_NUMBER
            ]

            reference_speed = self.edges[edge_id][
                "reference_speed"
            ]

            congestion = calculate_congestion(
                vehicle_count=count,
                average_speed=speed,
                reference_speed=reference_speed,
                occupancy=occupancy,
                stopped_vehicles=stopped
            )

            observations.append({
                "edge_id": edge_id,
                "simulation_time": simulation_time,
                "vehicle_count": count,
                "average_speed_kmh": (
                    round(speed * 3.6, 2)
                    if count > 0 else None
                ),
                "occupancy": round(occupancy, 2),
                "stopped_vehicles": stopped,
                "congestion_index": congestion,
                "congestion_level": get_congestion_level(
                    congestion
                ),
                "data_origin": "simulated"
            })

        return observations
