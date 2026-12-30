
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.dialects.postgresql import insert
from geoalchemy2 import WKTElement

from app.core.database import SessionLocal

from app.core.simulation_config import (
    DATABASE_BATCH_SIZE
)

from app.models import (
    RoadSegment,
    DataSource,
    ProcessingRun,
    TrafficObservation
)


def batches(items, size=DATABASE_BATCH_SIZE):

    for index in range(0, len(items), size):
        yield items[index:index + size]


class TrafficRepository:

    def get_network_id(self, network_path):

        hasher = sha256()

        with Path(network_path).open("rb") as file:

            for chunk in iter(
                lambda: file.read(1024 * 1024),
                b""
            ):
                hasher.update(chunk)

        return hasher.hexdigest()

    def register_source(self):

        with SessionLocal.begin() as db:

            statement = insert(DataSource).values(
                name="SUMO Tunis",
                source_type="simulation",
                data_origin="simulated",
                description="SUMO traffic simulation"
            )

            statement = statement.on_conflict_do_nothing(
                index_elements=["name"]
            )

            db.execute(statement)

            source_id = db.scalar(
                select(DataSource.id).where(
                    DataSource.name == "SUMO Tunis"
                )
            )

            return source_id

    def register_network(self, network_id, features):

        records = []

        for feature in features:

            properties = feature["properties"]

            coordinates = feature["geometry"][
                "coordinates"
            ]

            coordinate_string = ", ".join(
                f"{longitude} {latitude}"
                for longitude, latitude in coordinates
            )

            geometry = WKTElement(
                f"LINESTRING ({coordinate_string})",
                srid=4326
            )

            records.append({
                "network_id": network_id,
                "edge_id": properties["edge_id"],
                "length_m": properties["length_m"],
                "reference_speed_kmh":
                    properties["reference_speed_kmh"],
                "geometry": geometry
            })

        with SessionLocal.begin() as db:

            for batch in batches(records):

                statement = insert(
                    RoadSegment
                ).values(batch)

                statement = (
                    statement.on_conflict_do_nothing(
                        constraint="uq_network_edge"
                    )
                )

                db.execute(statement)

            result = db.execute(
                select(
                    RoadSegment.edge_id,
                    RoadSegment.id
                ).where(
                    RoadSegment.network_id == network_id
                )
            )

            return dict(result.all())

    def create_run(
        self,
        run_id,
        source_id,
        scenario
    ):

        with SessionLocal.begin() as db:

            run = ProcessingRun(
                id=UUID(str(run_id)),
                source_id=source_id,
                scenario=scenario,
                status="starting"
            )

            db.add(run)

    def update_run_status(
        self,
        run_id,
        status,
        error=None
    ):

        values = {
            "status": status,
            "error": error
        }

        if status in (
            "completed",
            "stopped",
            "error"
        ):

            values["finished_at"] = datetime.now(
                timezone.utc
            )

        with SessionLocal.begin() as db:

            statement = (
                update(ProcessingRun)
                .where(
                    ProcessingRun.id == UUID(str(run_id))
                )
                .values(**values)
            )

            db.execute(statement)

    def save_observations(
        self,
        run_id,
        observations,
        segment_mapping
    ):

        records = []

        for observation in observations:

            segment_id = segment_mapping.get(
                observation["edge_id"]
            )

            if segment_id is None:
                raise ValueError(
                    "Unknown road segment: "
                    + observation["edge_id"]
                )

            records.append({
                "run_id": UUID(str(run_id)),
                "road_segment_id": segment_id,
                "simulation_time":
                    observation["simulation_time"],
                "vehicle_count":
                    observation["vehicle_count"],
                "average_speed_kmh":
                    observation["average_speed_kmh"],
                "occupancy":
                    observation["occupancy"],
                "stopped_vehicles":
                    observation["stopped_vehicles"],
                "congestion_index":
                    observation["congestion_index"],
                "validation_status": "pending"
            })

        inserted_count = 0

        with SessionLocal.begin() as db:

            statement = (
                insert(TrafficObservation)
                .on_conflict_do_nothing(
                    constraint="uq_simulation_observation"
                )
                .returning(TrafficObservation.id)
            )

            for batch in batches(records):

                result = db.execute(statement, batch)

                inserted_count += len(result.scalars().all())

        return inserted_count

    def save_vision_run(
        self,
        metadata,
        observations,
    ):

        run_id = UUID(
            str(metadata["vision_run_id"])
        )

        source_recording_id = UUID(
            str(metadata["source_run_id"])
        )

        network_id = metadata["network_sha256"]

        source_name = "SUMO Synthetic Camera"

        edge_ids = {
            observation["edge_id"]
            for observation in observations
        }

        with SessionLocal.begin() as db:

            # 1. Resolve existing road segments

            result = db.execute(
                select(
                    RoadSegment.edge_id,
                    RoadSegment.id,
                ).where(
                    RoadSegment.network_id == network_id,
                    RoadSegment.edge_id.in_(edge_ids),
                )
            )

            segment_mapping = dict(result.all())

            missing_edges = (
                edge_ids - segment_mapping.keys()
            )

            if missing_edges:
                raise ValueError(
                    "Road segments not registered "
                    "for this network: "
                    + ", ".join(sorted(missing_edges))
                )

            # 2. Register the computer vision source

            statement = insert(DataSource).values(
                name=source_name,
                source_type="synthetic_video",
                data_origin="simulated",
                acquisition_method="computer_vision",
                description=(
                    "Computer vision measurements "
                    "from SUMO synthetic camera videos"
                ),
            )

            db.execute(
                statement.on_conflict_do_nothing(
                    index_elements=["name"]
                )
            )

            source = db.scalar(
                select(DataSource).where(
                    DataSource.name == source_name
                )
            )

            if (
                source.data_origin != "simulated"
                or source.acquisition_method
                != "computer_vision"
                or source.source_type != "synthetic_video"
            ):
                raise ValueError(
                    "Incompatible existing data source"
                )

            # 3. Register the processing run

            statement = insert(ProcessingRun).values(
                id=run_id,
                source_id=source.id,
                scenario=metadata["scenario"],
                camera_id=metadata["camera_id"],
                source_recording_id=source_recording_id,
                status="starting",
            )

            db.execute(
                statement.on_conflict_do_nothing(
                    index_elements=["id"]
                )
            )

            run = db.scalar(
                select(ProcessingRun)
                .where(ProcessingRun.id == run_id)
                .with_for_update()
            )

            if (
                run.source_id != source.id
                or run.scenario != metadata["scenario"]
                or run.camera_id != metadata["camera_id"]
                or run.source_recording_id
                != source_recording_id
            ):
                raise ValueError(
                    "Existing processing run mismatch"
                )

            # 4. Prepare traffic observations

            records = []

            for observation in observations:

                records.append({
                    "run_id": run_id,

                    "road_segment_id":
                        segment_mapping[
                            observation["edge_id"]
                        ],

                    "simulation_time": None,

                    "video_timestamp_seconds":
                        observation["video_timestamp_seconds"],

                    "vehicle_count":
                        observation["vehicle_count"],

                    "average_speed_kmh":
                        observation["average_speed_kmh"],

                    "speed_measurement_count":
                        observation["speed_measurement_count"],

                    "occupancy":
                        observation["occupancy"],

                    "stopped_vehicles":
                        observation["stopped_vehicles"],

                    "congestion_index":
                        observation["congestion_index"],

                    "observation_scope":
                        "camera_visible_segment",

                    "occupancy_method":
                        "bbox_visible_segment_area",

                    "validation_status": "pending",
                })

            # 5. Insert observations without duplicates

            inserted_count = 0

            for batch in batches(records):

                statement = insert(
                    TrafficObservation
                ).values(batch)

                statement = (
                    statement.on_conflict_do_nothing(
                        constraint="uq_video_observation"
                    ).returning(TrafficObservation.id)
                )

                result = db.execute(statement)

                inserted_count += len(result.scalars().all())

            # 6. Verify persisted observations

            total_count = db.scalar(
                select(
                    func.count(TrafficObservation.id)
                ).where(
                    TrafficObservation.run_id == run_id
                )
            )

            valid_count = db.scalar(
                select(
                    func.count(TrafficObservation.id)
                ).where(
                    TrafficObservation.run_id == run_id,
                    TrafficObservation.congestion_index
                    .is_not(None),
                )
            )

            null_count = total_count - valid_count

            if (
                total_count != metadata["total_observations"]
                or valid_count != metadata["valid_observations"]
                or null_count
                != metadata["unavailable_observations"]
            ):
                raise ValueError(
                    "Persisted observation counts mismatch"
                )

            # 7. Mark the import as completed

            run.status = "completed"
            run.error = None

            if run.finished_at is None:
                run.finished_at = datetime.now(
                    timezone.utc
                )

            return {
                "vision_run_id": str(run_id),

                "source_recording_id":
                    str(source_recording_id),

                "source_id": source.id,

                "scenario": metadata["scenario"],

                "camera_id": metadata["camera_id"],

                "data_origin": "simulated",

                "acquisition_method":
                    "computer_vision",

                "associated_road_segments":
                    len(segment_mapping),

                "inserted_observations":
                    inserted_count,

                "existing_observations":
                    total_count - inserted_count,

                "total_observations": total_count,

                "valid_observations": valid_count,

                "unavailable_observations":
                    null_count,

                "status": "completed",
            }


    def get_statistics(self):

        with SessionLocal() as db:

            return {
                "road_segments": db.scalar(
                    select(
                        func.count(RoadSegment.id)
                    )
                ),
                "data_sources": db.scalar(
                    select(
                        func.count(DataSource.id)
                    )
                ),
                "processing_runs": db.scalar(
                    select(
                        func.count(ProcessingRun.id)
                    )
                ),
                "traffic_observations": db.scalar(
                    select(
                        func.count(TrafficObservation.id)
                    )
                )
            }


traffic_repository = TrafficRepository()
