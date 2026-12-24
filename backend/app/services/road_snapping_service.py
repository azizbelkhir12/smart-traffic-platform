import math

from app.core.routing_config import (
    ROAD_SNAP_RADIUS_METERS,
    ROAD_SNAP_FALLBACK_RADIUS_METERS,
    MAX_ROAD_SNAP_CANDIDATES,
)

from app.services.routing_network_service import (
    routing_network_service,
)


class RoadSnappingService:

    @staticmethod
    def project_point_to_shape(x, y, shape):

        best = None
        accumulated_length = 0.0

        for start, end in zip(shape[:-1], shape[1:]):

            ax, ay = start[:2]
            bx, by = end[:2]

            dx = bx - ax
            dy = by - ay

            squared_length = dx * dx + dy * dy

            if squared_length <= 1e-12:
                continue

            segment_length = math.sqrt(squared_length)

            fraction = (
                (x - ax) * dx
                + (y - ay) * dy
            ) / squared_length

            fraction = max(0.0, min(1.0, fraction))

            projected_x = ax + fraction * dx
            projected_y = ay + fraction * dy

            distance = math.hypot(
                x - projected_x,
                y - projected_y,
            )

            if best is None or distance < best["distance_m"]:

                best = {
                    "x": projected_x,
                    "y": projected_y,
                    "distance_m": distance,
                    "shape_offset_m": (
                        accumulated_length
                        + fraction * segment_length
                    ),
                }

            accumulated_length += segment_length

        if best is None:
            return None

        best["shape_length_m"] = accumulated_length

        return best

    def snap(
        self,
        latitude: float,
        longitude: float,
        radius: float = ROAD_SNAP_RADIUS_METERS,
        max_candidates: int = MAX_ROAD_SNAP_CANDIDATES,
    ):

        # Validate GPS coordinates

        if not (
            -90 <= latitude <= 90
            and -180 <= longitude <= 180
        ):
            raise ValueError("Invalid GPS coordinates")

        if not math.isfinite(radius) or radius <= 0:
            raise ValueError("Invalid snapping radius")

        if max_candidates <= 0:
            raise ValueError(
                "Invalid maximum candidate count"
            )

        # Load cached SUMO network

        network = routing_network_service.get_network()

        # Convert GPS coordinates to SUMO coordinates

        x, y = network.convertLonLat2XY(
            longitude,
            latitude,
        )

        # Find nearby lanes

        nearby_lanes = network.getNeighboringLanes(
            x,
            y,
            radius,
            includeJunctions=False,
        )

        candidates_by_edge = {}

        for lane, _ in nearby_lanes:

            # Only passenger-accessible lanes

            if not lane.allows("passenger"):
                continue

            edge = lane.getEdge()

            # Exclude internal edges

            if edge.getID().startswith(":"):
                continue

            # Project selected location onto lane geometry

            projection = self.project_point_to_shape(
                x,
                y,
                lane.getShape(),
            )

            if projection is None:
                continue

            if projection["distance_m"] > radius:
                continue

            # Convert snapped position back to GPS

            snapped_lon, snapped_lat = (
                network.convertXY2LonLat(
                    projection["x"],
                    projection["y"],
                )
            )

            position_fraction = (
                projection["shape_offset_m"]
                / projection["shape_length_m"]
            )

            candidate = {
                "edge_id": edge.getID(),

                "lane_id": lane.getID(),

                "distance_m": projection["distance_m"],

                "edge_length_m": edge.getLength(),

                "position_fraction": position_fraction,

                "edge_offset_m": (
                    position_fraction * edge.getLength()
                ),

                "snapped_latitude": snapped_lat,

                "snapped_longitude": snapped_lon,

                "snapped_x": projection["x"],

                "snapped_y": projection["y"],
            }

            # Keep the nearest lane for each directed edge

            existing = candidates_by_edge.get(
                edge.getID()
            )

            if (
                existing is None
                or candidate["distance_m"]
                < existing["distance_m"]
            ):
                candidates_by_edge[edge.getID()] = candidate

        # Sort candidates by snapping distance

        candidates = sorted(
            candidates_by_edge.values(),
            key=lambda candidate: (
                candidate["distance_m"],
                candidate["edge_id"],
            ),
        )

        return {
            "latitude": latitude,
            "longitude": longitude,
            "x": x,
            "y": y,

            "candidate_count": min(
                len(candidates),
                max_candidates,
            ),

            "candidates": candidates[:max_candidates],
        }

    def snap_adaptive(
        self,
        latitude: float,
        longitude: float,
    ):

        # First attempt: standard snapping (50 metres)

        result = self.snap(
            latitude=latitude,
            longitude=longitude,
            radius=ROAD_SNAP_RADIUS_METERS,
        )

        if result["candidates"]:

            return {
                **result,

                "status": "available",

                "snapping_method": "standard",

                "search_radius_m": ROAD_SNAP_RADIUS_METERS,

                "warning": None,
            }

        # Second attempt: extended snapping (100 metres)

        result = self.snap(
            latitude=latitude,
            longitude=longitude,
            radius=ROAD_SNAP_FALLBACK_RADIUS_METERS,
        )

        if result["candidates"]:

            return {
                **result,

                "status": "available",

                "snapping_method": "extended",

                "search_radius_m": (
                    ROAD_SNAP_FALLBACK_RADIUS_METERS
                ),

                "warning": (
                    "The selected location is more than "
                    f"{ROAD_SNAP_RADIUS_METERS:g} metres "
                    "from the nearest accessible road"
                ),
            }

        # No accessible road found

        return {
            **result,

            "status": "unavailable",

            "snapping_method": None,

            "search_radius_m": (
                ROAD_SNAP_FALLBACK_RADIUS_METERS
            ),

            "warning": (
                "No accessible passenger road "
                "within the maximum snapping radius"
            ),
        }


# Service singleton

road_snapping_service = RoadSnappingService()