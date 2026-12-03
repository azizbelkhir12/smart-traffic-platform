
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

            for batch in batches(records):

                statement = insert(
                    TrafficObservation
                ).values(batch)

                statement = (
                    statement.on_conflict_do_nothing(
                        constraint="uq_simulation_observation"
                    )
                )

                result = db.execute(statement)

                inserted_count += result.rowcount

        return inserted_count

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
