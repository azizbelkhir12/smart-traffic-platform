import json
import math

import numpy as np

from sqlalchemy import text

from app.core.routing_config import (
    METRIC_SRID,
    MATCHING_DISTANCE_METERS,
    MIN_MATCHED_LENGTH_METERS,
    MAX_DIRECTION_DIFFERENCE_DEGREES,
    ROUTE_SAMPLE_INTERVAL_METERS,
)

from app.repositories.route_repository import (
    route_repository,
)

from app.services.camera_coverage_service import (
    camera_coverage_service,
)


class RouteMatchingService:

    AMBIGUITY_MARGIN_METERS = 1.0

    # ==================================================
    # ROUTE GEOMETRY
    # ==================================================

    def build_route_geometry(self, route):

        coordinates = route["coordinates"]

        if len(coordinates) < 2:
            raise ValueError(
                "Route must contain at least two coordinates"
            )

        return {
            "type": "LineString",
            "coordinates": [
                [lng, lat]
                for lat, lng in coordinates
            ],
        }

    def project_route(self, db, geometry):

        statement = text("""
            SELECT ST_AsGeoJSON(
                ST_Transform(
                    ST_SetSRID(
                        ST_GeomFromGeoJSON(:geometry),
                        4326
                    ),
                    :metric_srid
                )
            )
        """)

        result = db.scalar(
            statement,
            {
                "geometry": json.dumps(geometry),
                "metric_srid": METRIC_SRID,
            },
        )

        return json.loads(result)["coordinates"]

    # ==================================================
    # GEOMETRIC MATCHING
    # ==================================================

    def nearest_segment(self, point, coordinates):

        points = np.asarray(
            coordinates,
            dtype=float,
        )

        if len(points) < 2:
            return None

        starts = points[:-1]
        vectors = points[1:] - starts

        lengths_squared = np.sum(
            vectors * vectors,
            axis=1,
        )

        valid = lengths_squared > 1e-12

        if not np.any(valid):
            return None

        starts = starts[valid]
        vectors = vectors[valid]
        lengths_squared = lengths_squared[valid]

        fractions = np.sum(
            (point - starts) * vectors,
            axis=1,
        ) / lengths_squared

        fractions = np.clip(
            fractions,
            0.0,
            1.0,
        )

        projections = (
            starts
            + fractions[:, None] * vectors
        )

        distances = np.linalg.norm(
            projections - point,
            axis=1,
        )

        index = int(np.argmin(distances))

        return {
            "distance": float(distances[index]),
            "point": projections[index],
            "direction": vectors[index],
        }

    def angle_difference(self, first, second):

        denominator = (
            np.linalg.norm(first)
            * np.linalg.norm(second)
        )

        if denominator <= 1e-12:
            return 180.0

        cosine = np.dot(
            first,
            second,
        ) / denominator

        cosine = np.clip(
            cosine,
            -1.0,
            1.0,
        )

        return math.degrees(
            math.acos(float(cosine))
        )

    def get_visible_parts(self, geometry):

        if geometry["type"] == "LineString":
            return [geometry["coordinates"]]

        if geometry["type"] == "MultiLineString":
            return geometry["coordinates"]

        return []

    # ==================================================
    # DIRECTION-SENSITIVE SAMPLE MATCHING
    # ==================================================

    def match_sample(
        self,
        point,
        direction,
        candidates,
    ):

        compatible = []

        for candidate in candidates:

            visible_matches = []

            for part in self.get_visible_parts(
                candidate["visible_geometry"]
            ):

                match = self.nearest_segment(
                    point,
                    part,
                )

                if match is not None:
                    visible_matches.append(match)

            if not visible_matches:
                continue

            nearest = min(
                visible_matches,
                key=lambda item: item["distance"],
            )

            distance = nearest["distance"]

            if distance > MATCHING_DISTANCE_METERS:
                continue

            # Use the original directed road geometry
            # to determine the direction of travel.

            full_match = self.nearest_segment(
                nearest["point"],
                candidate["full_geometry"]["coordinates"],
            )

            if full_match is None:
                continue

            angle = self.angle_difference(
                direction,
                full_match["direction"],
            )

            if angle > MAX_DIRECTION_DIFFERENCE_DEGREES:
                continue

            compatible.append({
                "candidate": candidate,
                "distance": distance,
                "angle": angle,
            })

        compatible.sort(
            key=lambda item: item["distance"]
        )

        if not compatible:
            return None

        if len(compatible) > 1:

            difference = (
                compatible[1]["distance"]
                - compatible[0]["distance"]
            )

            if difference < self.AMBIGUITY_MARGIN_METERS:
                return None

        return compatible[0]

    # ==================================================
    # SHARED ROUTE MATCHING ALGORITHM
    # ==================================================

    def match_candidates(
        self,
        db,
        route_geometry,
        candidates,
    ):

        coordinates = np.asarray(
            self.project_route(
                db,
                route_geometry,
            ),
            dtype=float,
        )

        matches = {}

        total_length = 0.0

        for start, end in zip(
            coordinates[:-1],
            coordinates[1:],
        ):

            direction = end - start

            length = float(
                np.linalg.norm(direction)
            )

            if length <= 1e-12:
                continue

            total_length += length

            sample_count = max(
                1,
                math.ceil(
                    length / ROUTE_SAMPLE_INTERVAL_METERS
                ),
            )

            sample_length = length / sample_count

            for index in range(sample_count):

                fraction = (
                    index + 0.5
                ) / sample_count

                point = start + fraction * direction

                match = self.match_sample(
                    point,
                    direction,
                    candidates,
                )

                if match is None:
                    continue

                candidate = match["candidate"]

                segment_id = candidate["road_segment_id"]

                if segment_id not in matches:

                    matches[segment_id] = {
                        "road_segment_id": segment_id,

                        "edge_id": candidate["edge_id"],

                        "congestion_index": float(
                            candidate["average_congestion"]
                        ),

                        "valid_observations":
                            candidate["valid_observations"],

                        "matched_length_m": 0.0,
                    }

                matches[segment_id][
                    "matched_length_m"
                ] += sample_length

        matched_segments = [
            segment
            for segment in matches.values()
            if segment["matched_length_m"]
            >= MIN_MATCHED_LENGTH_METERS
        ]

        matched_length = sum(
            segment["matched_length_m"]
            for segment in matched_segments
        )

        coverage = (
            matched_length / total_length
            if total_length > 0
            else 0.0
        )

        coverage = min(
            1.0,
            max(0.0, coverage),
        )

        return {
            "route_length_m": total_length,

            "matched_length_m": matched_length,

            "unmatched_length_m": max(
                0.0,
                total_length - matched_length,
            ),

            "coverage_percentage": coverage * 100,

            "candidate_count": len(candidates),

            "matched_segment_count": len(
                matched_segments
            ),

            "matched_segments": matched_segments,
        }

    # ==================================================
    # COMPUTER VISION ROUTE MATCHING
    # ==================================================

    def match_route(
        self,
        db,
        route,
        run_id,
    ):

        run, source = route_repository.get_traffic_run(
            db,
            run_id,
        )

        route_geometry = self.build_route_geometry(
            route
        )

        camera_geometry = (
            camera_coverage_service.get_coverage(
                run.camera_id
            )
        )

        candidates = (
            route_repository.get_candidate_segments(
                db=db,
                run_id=run_id,
                route_geometry=route_geometry,
                camera_geometry=camera_geometry,
            )
        )

        result = self.match_candidates(
            db=db,
            route_geometry=route_geometry,
            candidates=candidates,
        )

        return {
            "route_id": route["id"],
            "run_id": str(run_id),
            "scenario": run.scenario,
            "camera_id": run.camera_id,
            "data_origin": source.data_origin,
            "acquisition_method": "computer_vision",
            "observation_scope": "camera_visible_segment",
            **result,
        }

    # ==================================================
    # NETWORK-WIDE SIMULATION ROUTE MATCHING
    # ==================================================

    def match_simulation_route(
        self,
        db,
        route,
        run_id,
        simulation_time: float,
    ):

        snapshot = (
            route_repository.get_simulation_snapshot(
                db=db,
                run_id=run_id,
                simulation_time=simulation_time,
            )
        )

        route_geometry = self.build_route_geometry(
            route
        )

        candidates = (
            route_repository
            .get_simulation_candidate_segments(
                db=db,
                run_id=run_id,
                simulation_time=simulation_time,
                route_geometry=route_geometry,
            )
        )

        result = self.match_candidates(
            db=db,
            route_geometry=route_geometry,
            candidates=candidates,
        )

        return {
            "route_id": route["id"],
            "run_id": str(run_id),
            "scenario": snapshot["scenario"],
            "simulation_time": simulation_time,
            "camera_id": None,
            "data_origin": snapshot["data_origin"],
            "acquisition_method": "traci",
            "observation_scope": "full_edge",
            **result,
        }


route_matching_service = RouteMatchingService()