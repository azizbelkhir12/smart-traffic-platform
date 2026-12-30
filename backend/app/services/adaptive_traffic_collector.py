from app.services.traffic_collector import TrafficCollector

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level,
)


class AdaptiveTrafficCollector(TrafficCollector):

    def initialize_edges(self):

        self.incoming_edges = {}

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
                    "coordinates": coordinates,
                },
            }

            self.incoming_edges[edge_id] = {
                incoming.getID()
                for incoming in edge.getIncoming()
                if incoming.allows("passenger")
            }

        self.last_statistics = {}

        print(
            f"Adaptive collector initialized: "
            f"{len(self.edges):,} road segments"
        )

        print("Permanent edge subscriptions: 0")

    def find_candidate_edges(self):

        vehicle_ids = (
            self.connection.vehicle.getIDList()
        )

        candidates = set()

        for vehicle_id in vehicle_ids:

            edge_id = (
                self.connection.vehicle.getRoadID(
                    vehicle_id
                )
            )

            if edge_id in self.edges:

                candidates.add(edge_id)

                candidates.update(
                    self.incoming_edges.get(
                        edge_id, set()
                    )
                )

            elif edge_id.startswith(":"):

                # Vehicle currently crossing a junction.

                route = (
                    self.connection.vehicle.getRoute(
                        vehicle_id
                    )
                )

                route_index = (
                    self.connection.vehicle.getRouteIndex(
                        vehicle_id
                    )
                )

                for index in (
                    route_index - 1,
                    route_index,
                    route_index + 1,
                ):

                    if 0 <= index < len(route):

                        candidates.add(route[index])

        return (
            candidates.intersection(self.edges),
            len(vehicle_ids),
        )

    def collect(self, simulation_time):

        candidates, active_vehicles = (
            self.find_candidate_edges()
        )

        observations = []

        occupied_edges = 0

        edge_api = self.connection.edge

        for edge_id, edge in self.edges.items():

            if edge_id in candidates:

                count = (
                    edge_api.getLastStepVehicleNumber(
                        edge_id
                    )
                )

                speed = max(
                    0.0,
                    edge_api.getLastStepMeanSpeed(
                        edge_id
                    )
                )

                occupancy = (
                    edge_api.getLastStepOccupancy(
                        edge_id
                    )
                )

                stopped = (
                    edge_api.getLastStepHaltingNumber(
                        edge_id
                    )
                )

                if count > 0:
                    occupied_edges += 1

                congestion = calculate_congestion(
                    vehicle_count=count,
                    average_speed=speed,
                    reference_speed=edge[
                        "reference_speed"
                    ],
                    occupancy=occupancy,
                    stopped_vehicles=stopped,
                )

            else:

                count = 0
                speed = 0.0
                occupancy = 0.0
                stopped = 0
                congestion = 0.0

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
                "data_origin": "simulated",
            })

        self.last_statistics = {
            "active_vehicles": active_vehicles,
            "total_edges": len(self.edges),
            "queried_edges": len(candidates),
            "occupied_edges": occupied_edges,
            "reconstructed_edges": (
                len(self.edges) - len(candidates)
            ),
            "query_reduction_percentage": (
                1 - len(candidates) / len(self.edges)
            ) * 100,
        }

        return observations