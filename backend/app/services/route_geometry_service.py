import math

from app.services.routing_network_service import (
    routing_network_service,
)


class RouteGeometryService:

    EPSILON = 1e-9

    @staticmethod
    def shape_length(shape):

        return sum(
            math.hypot(
                end[0] - start[0],
                end[1] - start[1],
            )

            for start, end in zip(
                shape[:-1],
                shape[1:],
            )
        )

    def clip_shape(
        self,
        shape,
        start_fraction=0.0,
        end_fraction=1.0,
    ):

        if not (
            0 <= start_fraction
            <= end_fraction <= 1
        ):
            raise ValueError(
                "Invalid clipping fractions"
            )

        if len(shape) < 2:
            raise ValueError(
                "Invalid road geometry"
            )

        total_length = self.shape_length(shape)

        if total_length <= 0:
            raise ValueError(
                "Empty road geometry"
            )

        start_distance = (
            total_length * start_fraction
        )

        end_distance = (
            total_length * end_fraction
        )

        clipped = []

        accumulated = 0.0

        def append_point(point):

            if not clipped or math.dist(
                clipped[-1], point
            ) > self.EPSILON:

                clipped.append(point)

        for start, end in zip(
            shape[:-1],
            shape[1:],
        ):

            ax, ay = start[:2]

            bx, by = end[:2]

            segment_length = math.hypot(
                bx - ax,
                by - ay,
            )

            if segment_length <= self.EPSILON:
                continue

            segment_start = accumulated

            segment_end = (
                accumulated + segment_length
            )

            overlap_start = max(
                segment_start,
                start_distance,
            )

            overlap_end = min(
                segment_end,
                end_distance,
            )

            if overlap_start <= overlap_end:

                first_ratio = (
                    overlap_start - segment_start
                ) / segment_length

                last_ratio = (
                    overlap_end - segment_start
                ) / segment_length

                first_point = (
                    ax + first_ratio * (bx - ax),
                    ay + first_ratio * (by - ay),
                )

                last_point = (
                    ax + last_ratio * (bx - ax),
                    ay + last_ratio * (by - ay),
                )

                append_point(first_point)

                append_point(last_point)

            accumulated = segment_end

        return clipped

    def build_route_geometry(
        self,
        route,
        start_candidate,
        end_candidate,
    ):

        network = (
            routing_network_service.get_network()
        )

        edges = (
            routing_network_service.get_passenger_edges()
        )

        edge_ids = route["edge_ids"]

        if not edge_ids:
            raise ValueError("Empty itinerary")

        if edge_ids[0] != start_candidate["edge_id"]:
            raise ValueError("Invalid departure edge")

        if edge_ids[-1] != end_candidate["edge_id"]:
            raise ValueError("Invalid destination edge")

        start_fraction = (
            start_candidate["position_fraction"]
        )

        end_fraction = (
            end_candidate["position_fraction"]
        )

        coordinates = []

        geometry_segments = []

        for index, edge_id in enumerate(edge_ids):

            edge = edges[edge_id]

            shape = edge.getShape()

            first = index == 0

            last = index == len(edge_ids) - 1

            lower = (
                start_fraction if first else 0.0
            )

            upper = (
                end_fraction if last else 1.0
            )

            clipped = self.clip_shape(
                shape=shape,
                start_fraction=lower,
                end_fraction=upper,
            )

            segment_coordinates = []

            for x, y in clipped:

                longitude, latitude = (
                    network.convertXY2LonLat(x, y)
                )

                point = [
                    float(latitude),
                    float(longitude),
                ]

                segment_coordinates.append(point)

                if (
                    not coordinates
                    or coordinates[-1] != point
                ):

                    coordinates.append(point)

            geometry_segments.append({
                "edge_id": edge_id,

                "coordinates":
                    segment_coordinates,

                "travelled_length_m":
                    route["segments"][index][
                        "travelled_length_m"
                    ],
            })

        if len(coordinates) < 2:
            raise ValueError(
                "Insufficient itinerary coordinates"
            )

        return {
            "coordinates": coordinates,

            "geometry_segments": geometry_segments,

            "coordinate_count": len(coordinates),

            "geometry_type": "LineString",

            "coordinate_order": "latitude_longitude",
        }

    def enrich_recommendation(self, result):

        if not result["routes"]:
            return result

        start_candidate = result[
            "selected_departure"
        ]

        end_candidate = result[
            "selected_destination"
        ]

        routes = []

        for route in result["routes"]:

            geometry = self.build_route_geometry(
                route=route,

                start_candidate=start_candidate,

                end_candidate=end_candidate,
            )

            routes.append({
                **route,
                **geometry,
            })

        return {
            **result,
            "routes": routes,
        }


route_geometry_service = RouteGeometryService()