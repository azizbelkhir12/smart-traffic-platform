import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.routing_config import (
    METRIC_SRID,
    MATCHING_DISTANCE_METERS,
)

from app.repositories.vision_repository import (
    vision_repository,
)


class RouteRepository:

    # ==================================================
    # COMPUTER VISION TRAFFIC RUN
    # ==================================================

    def get_traffic_run(
        self,
        db: Session,
        run_id,
    ):

        result = vision_repository.get_run(
            db,
            run_id,
        )

        if result is None:
            raise ValueError("Vision run not found")

        run, source = result

        if run.status != "completed":
            raise ValueError("Vision run is not completed")

        if source.acquisition_method != "computer_vision":
            raise ValueError("Invalid acquisition method")

        if not run.camera_id:
            raise ValueError("Camera information unavailable")

        return run, source

    # ==================================================
    # COMPUTER VISION CANDIDATE SEGMENTS
    # ==================================================

    def get_candidate_segments(
        self,
        db: Session,
        run_id,
        route_geometry,
        camera_geometry,
    ):

        statement = text("""
            WITH route AS (
                SELECT ST_Transform(
                    ST_SetSRID(
                        ST_GeomFromGeoJSON(:route_geometry),
                        4326
                    ),
                    :metric_srid
                ) AS geom
            ),

            camera AS (
                SELECT ST_Transform(
                    ST_SetSRID(
                        ST_GeomFromGeoJSON(:camera_geometry),
                        4326
                    ),
                    :metric_srid
                ) AS geom
            ),

            observations AS (
                SELECT
                    road_segment_id,
                    AVG(congestion_index)
                        AS average_congestion,
                    COUNT(congestion_index)
                        AS valid_observations

                FROM traffic_observations

                WHERE run_id = :run_id
                    AND congestion_index IS NOT NULL
                    AND validation_status <> 'rejected'
                    AND observation_scope =
                        'camera_visible_segment'

                GROUP BY road_segment_id
            ),

            visible_segments AS (
                SELECT
                    rs.id AS road_segment_id,
                    rs.edge_id,
                    rs.name,
                    obs.average_congestion,
                    obs.valid_observations,

                    ST_Transform(
                        rs.geometry,
                        :metric_srid
                    ) AS full_geometry,

                    ST_CollectionExtract(
                        ST_Intersection(
                            ST_Transform(
                                rs.geometry,
                                :metric_srid
                            ),
                            camera.geom
                        ),
                        2
                    ) AS visible_geometry

                FROM road_segments rs

                JOIN observations obs
                    ON obs.road_segment_id = rs.id

                CROSS JOIN camera
            )

            SELECT
                vs.road_segment_id,
                vs.edge_id,
                vs.name,
                vs.average_congestion,
                vs.valid_observations,

                ST_Length(
                    vs.visible_geometry
                ) AS visible_length_m,

                ST_Distance(
                    vs.visible_geometry,
                    route.geom
                ) AS distance_to_route_m,

                ST_AsGeoJSON(
                    vs.full_geometry
                ) AS full_geometry,

                ST_AsGeoJSON(
                    vs.visible_geometry
                ) AS visible_geometry

            FROM visible_segments vs

            CROSS JOIN route

            WHERE NOT ST_IsEmpty(
                vs.visible_geometry
            )

            AND ST_DWithin(
                vs.visible_geometry,
                route.geom,
                :matching_distance
            )

            ORDER BY distance_to_route_m
        """)

        result = db.execute(
            statement,
            {
                "run_id": run_id,
                "route_geometry": json.dumps(
                    route_geometry
                ),
                "camera_geometry": json.dumps(
                    camera_geometry
                ),
                "metric_srid": METRIC_SRID,
                "matching_distance":
                    MATCHING_DISTANCE_METERS,
            },
        )

        return self._parse_candidates(result)

    # ==================================================
    # SIMULATION TRAFFIC SNAPSHOT
    # ==================================================

    def get_simulation_snapshot(
        self,
        db: Session,
        run_id,
        simulation_time: float,
    ):

        statement = text("""
            SELECT
                pr.id AS run_id,
                pr.scenario,
                ds.data_origin,
                ds.acquisition_method,

                COUNT(t.id)
                    AS observation_count

            FROM processing_runs pr

            JOIN data_sources ds
                ON pr.source_id = ds.id

            JOIN traffic_observations t
                ON t.run_id = pr.id

            WHERE pr.id = :run_id
                AND pr.status = 'completed'
                AND ds.acquisition_method = 'traci'
                AND ds.data_origin = 'simulated'

                AND t.simulation_time =
                    :simulation_time

                AND t.observation_scope = 'full_edge'
                AND t.validation_status <> 'rejected'
                AND t.congestion_index BETWEEN 0 AND 1

            GROUP BY
                pr.id,
                pr.scenario,
                ds.data_origin,
                ds.acquisition_method
        """)

        result = db.execute(
            statement,
            {
                "run_id": run_id,
                "simulation_time": simulation_time,
            },
        ).mappings().first()

        if result is None:
            raise ValueError(
                "Valid simulation snapshot not found"
            )

        return dict(result)

    # ==================================================
    # NETWORK-WIDE SIMULATION CANDIDATE SEGMENTS
    # ==================================================

    def get_simulation_candidate_segments(
        self,
        db: Session,
        run_id,
        simulation_time: float,
        route_geometry,
    ):

        statement = text("""
            WITH route AS (
                SELECT ST_SetSRID(
                    ST_GeomFromGeoJSON(:route_geometry),
                    4326
                ) AS geom
            ),

            candidates AS (
                SELECT
                    rs.id AS road_segment_id,
                    rs.edge_id,
                    rs.name,

                    t.congestion_index
                        AS average_congestion,

                    1 AS valid_observations,

                    ST_Transform(
                        rs.geometry,
                        :metric_srid
                    ) AS metric_geometry,

                    ST_Transform(
                        route.geom,
                        :metric_srid
                    ) AS metric_route

                FROM road_segments rs

                JOIN traffic_observations t
                    ON t.road_segment_id = rs.id

                JOIN processing_runs pr
                    ON pr.id = t.run_id

                JOIN data_sources ds
                    ON ds.id = pr.source_id

                CROSS JOIN route

                WHERE t.run_id = :run_id

                    AND pr.status = 'completed'
                    AND ds.acquisition_method = 'traci'
                    AND ds.data_origin = 'simulated'

                    AND t.simulation_time =
                        :simulation_time

                    AND t.observation_scope = 'full_edge'
                    AND t.validation_status <> 'rejected'
                    AND t.congestion_index BETWEEN 0 AND 1

                    AND ST_DWithin(
                        rs.geometry,
                        route.geom,
                        0.0002
                    )
            )

            SELECT
                road_segment_id,
                edge_id,
                name,
                average_congestion,
                valid_observations,

                ST_Length(
                    metric_geometry
                ) AS visible_length_m,

                ST_Distance(
                    metric_geometry,
                    metric_route
                ) AS distance_to_route_m,

                ST_AsGeoJSON(
                    metric_geometry
                ) AS full_geometry,

                ST_AsGeoJSON(
                    metric_geometry
                ) AS visible_geometry

            FROM candidates

            WHERE ST_DWithin(
                metric_geometry,
                metric_route,
                :matching_distance
            )

            ORDER BY distance_to_route_m
        """)

        result = db.execute(
            statement,
            {
                "run_id": run_id,
                "simulation_time": simulation_time,
                "route_geometry": json.dumps(
                    route_geometry
                ),
                "metric_srid": METRIC_SRID,
                "matching_distance":
                    MATCHING_DISTANCE_METERS,
            },
        )

        return self._parse_candidates(result)

    # ==================================================
    # SHARED GEOMETRY PARSING
    # ==================================================

    @staticmethod
    def _parse_candidates(result):

        candidates = []

        for row in result.mappings():

            candidate = dict(row)

            candidate["full_geometry"] = json.loads(
                candidate["full_geometry"]
            )

            candidate["visible_geometry"] = json.loads(
                candidate["visible_geometry"]
            )

            candidates.append(candidate)

        return candidates


route_repository = RouteRepository()