
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import (
    DataSource,
    ProcessingRun,
    RoadSegment,
    TrafficObservation,
)


class VisionRepository:

    def get_runs(
        self,
        db: Session,
        offset: int = 0,
        limit: int = 20,
    ):

        statement = (
            select(ProcessingRun, DataSource)
            .join(
                DataSource,
                ProcessingRun.source_id == DataSource.id,
            )
            .where(
                DataSource.acquisition_method
                == "computer_vision"
            )
            .order_by(
                ProcessingRun.started_at.desc(),
                ProcessingRun.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return db.execute(statement).all()

    def get_run(self, db: Session, run_id):

        statement = (
            select(ProcessingRun, DataSource)
            .join(
                DataSource,
                ProcessingRun.source_id == DataSource.id,
            )
            .where(
                ProcessingRun.id == run_id,
                DataSource.acquisition_method
                == "computer_vision",
            )
        )

        return db.execute(statement).one_or_none()

    def get_observations(
        self,
        db: Session,
        run_id,
        offset=0,
        limit=100,
        edge_id=None,
    ):

        conditions = [
            TrafficObservation.run_id == run_id
        ]

        if edge_id is not None:

            conditions.append(
                RoadSegment.edge_id == edge_id
            )

        statement = (
            select(
                TrafficObservation,
                RoadSegment.edge_id,
            )
            .join(
                RoadSegment,
                TrafficObservation.road_segment_id
                == RoadSegment.id,
            )
            .where(*conditions)
            .order_by(
                TrafficObservation
                .video_timestamp_seconds.asc(),
                TrafficObservation.id.asc(),
            )
            .offset(offset)
            .limit(limit)
        )

        count_statement = (
            select(
                func.count(TrafficObservation.id)
            )
            .join(
                RoadSegment,
                TrafficObservation.road_segment_id
                == RoadSegment.id,
            )
            .where(*conditions)
        )

        return {
            "total": db.scalar(count_statement),
            "rows": db.execute(statement).all(),
        }

    def get_segment_statistics(
        self,
        db: Session,
        run_id,
    ):

        statement = (
            select(
                RoadSegment.id.label(
                    "road_segment_id"
                ),

                RoadSegment.edge_id,

                RoadSegment.name,

                RoadSegment.reference_speed_kmh,

                func.count(
                    TrafficObservation.id
                ).label("total_observations"),

                func.count(
                    TrafficObservation.congestion_index
                ).label("valid_observations"),

                func.avg(
                    TrafficObservation.vehicle_count
                ).label("average_vehicle_count"),

                func.avg(
                    TrafficObservation.average_speed_kmh
                ).label("average_speed_kmh"),

                func.avg(
                    TrafficObservation.occupancy
                ).label("average_occupancy"),

                func.avg(
                    TrafficObservation.congestion_index
                ).label("average_congestion"),

                TrafficObservation.observation_scope,

                TrafficObservation.occupancy_method,
            )
            .join(
                TrafficObservation,
                TrafficObservation.road_segment_id
                == RoadSegment.id,
            )
            .where(
                TrafficObservation.run_id == run_id
            )
            .group_by(
                RoadSegment.id,
                RoadSegment.edge_id,
                RoadSegment.name,
                RoadSegment.reference_speed_kmh,
                TrafficObservation.observation_scope,
                TrafficObservation.occupancy_method,
            )
            .order_by(
                func.avg(
                    TrafficObservation.congestion_index
                ).desc().nulls_last(),
                RoadSegment.id,
            )
        )

        return db.execute(statement).mappings().all()

    def get_segment_geometries(
        self,
        db: Session,
        segment_ids,
    ):

        statement = (
            select(
                RoadSegment.id,
                func.ST_AsGeoJSON(
                    RoadSegment.geometry
                ).label("geometry"),
            )
            .where(
                RoadSegment.id.in_(segment_ids)
            )
        )

        return dict(
            db.execute(statement).all()
        )


vision_repository = VisionRepository()
