
import json

from app.repositories.vision_repository import (
    vision_repository,
)

from app.services.congestion_service import (
    get_congestion_level,
)


class VisionRunNotFoundError(Exception):
    pass


class VisionQueryService:

    @staticmethod
    def rounded(value, digits=4):

        if value is None:
            return None

        return round(float(value), digits)

    @staticmethod
    def congestion_level(index):

        if index is None:
            return "unavailable"

        return get_congestion_level(index)

    @staticmethod
    def serialize_run(run, source):

        return {
            "run_id": run.id,
            "source_recording_id":
                run.source_recording_id,
            "scenario": run.scenario,
            "camera_id": run.camera_id,
            "status": run.status,
            "data_origin": source.data_origin,
            "acquisition_method":
                source.acquisition_method,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "error": run.error,
        }

    def require_run(self, db, run_id):

        result = vision_repository.get_run(
            db,
            run_id,
        )

        if result is None:

            raise VisionRunNotFoundError(
                "Computer vision run not found"
            )

        return result

    def get_runs(
        self,
        db,
        offset=0,
        limit=20,
    ):

        rows = vision_repository.get_runs(
            db,
            offset,
            limit,
        )

        return [
            self.serialize_run(run, source)
            for run, source in rows
        ]

    def get_run(self, db, run_id):

        run, source = self.require_run(
            db,
            run_id,
        )

        return self.serialize_run(run, source)

    def get_observations(
        self,
        db,
        run_id,
        offset=0,
        limit=100,
        edge_id=None,
    ):

        run, source = self.require_run(
            db,
            run_id,
        )

        result = vision_repository.get_observations(
            db=db,
            run_id=run_id,
            offset=offset,
            limit=limit,
            edge_id=edge_id,
        )

        observations = []

        for observation, edge in result["rows"]:

            observations.append({

                "id": observation.id,

                "road_segment_id":
                    observation.road_segment_id,

                "edge_id": edge,

                "video_timestamp_seconds":
                    observation.video_timestamp_seconds,

                "vehicle_count":
                    observation.vehicle_count,

                "average_speed_kmh":
                    observation.average_speed_kmh,

                "speed_measurement_count":
                    observation.speed_measurement_count,

                "occupancy":
                    observation.occupancy,

                "stopped_vehicles":
                    observation.stopped_vehicles,

                "congestion_index":
                    observation.congestion_index,

                "congestion_level":
                    self.congestion_level(
                        observation.congestion_index
                    ),

                "observation_scope":
                    observation.observation_scope,

                "occupancy_method":
                    observation.occupancy_method,

                "validation_status":
                    observation.validation_status,

                "recorded_at":
                    observation.recorded_at,
            })

        return {
            "run_id": run.id,
            "data_origin": source.data_origin,
            "acquisition_method":
                source.acquisition_method,
            "offset": offset,
            "limit": limit,
            "total": result["total"],
            "observations": observations,
        }

    def get_segments(self, db, run_id):

        self.require_run(db, run_id)

        rows = vision_repository.get_segment_statistics(
            db,
            run_id,
        )

        segments = []

        for row in rows:

            total = row["total_observations"]
            valid = row["valid_observations"]

            congestion = self.rounded(
                row["average_congestion"]
            )

            segments.append({

                "road_segment_id":
                    row["road_segment_id"],

                "edge_id": row["edge_id"],

                "name": row["name"],

                "reference_speed_kmh":
                    row["reference_speed_kmh"],

                "total_observations": total,

                "valid_observations": valid,

                "unavailable_observations":
                    total - valid,

                "average_vehicle_count":
                    self.rounded(
                        row["average_vehicle_count"], 2
                    ),

                "average_speed_kmh":
                    self.rounded(
                        row["average_speed_kmh"], 2
                    ),

                "average_occupancy":
                    self.rounded(
                        row["average_occupancy"]
                    ),

                "average_congestion": congestion,

                "congestion_level":
                    self.congestion_level(
                        row["average_congestion"]
                    ),

                "observation_scope":
                    row["observation_scope"],

                "occupancy_method":
                    row["occupancy_method"],
            })

        return segments

    def get_network(self, db, run_id):

        run, source = self.require_run(
            db,
            run_id,
        )

        segments = self.get_segments(
            db,
            run_id,
        )

        segment_ids = [
            segment["road_segment_id"]
            for segment in segments
        ]

        geometries = (
            vision_repository.get_segment_geometries(
                db,
                segment_ids,
            )
        )

        features = []

        for segment in segments:

            segment_id = segment["road_segment_id"]

            geometry = json.loads(
                geometries[segment_id]
            )

            features.append({
                "type": "Feature",

                "id": segment_id,

                "geometry": geometry,

                "properties": {
                    **segment,

                    "data_origin":
                        source.data_origin,

                    "acquisition_method":
                        source.acquisition_method,

                    "camera_id": run.camera_id,

                    "geometry_scope": "full_edge",
                },
            })

        return {
            "type": "FeatureCollection",

            "features": features,

            "metadata": {
                "run_id": str(run.id),
                "scenario": run.scenario,
                "camera_id": run.camera_id,
                "data_origin": source.data_origin,
                "acquisition_method":
                    source.acquisition_method,
                "segment_count": len(features),
                "geometry_scope": "full_edge",
                "observation_scope":
                    "camera_visible_segment",
            },
        }


vision_query_service = VisionQueryService()
