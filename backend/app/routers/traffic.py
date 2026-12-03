
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.models import (
    RoadSegment,
    DataSource,
    ProcessingRun,
    TrafficObservation
)

from app.repositories.traffic_repository import (
    traffic_repository
)


router = APIRouter(
    prefix="/traffic",
    tags=["Traffic History"]
)


@router.get("/statistics")
def get_statistics():

    return traffic_repository.get_statistics()


@router.get("/runs")
def get_runs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):

    statement = (
        select(
            ProcessingRun,
            DataSource.data_origin
        )
        .join(
            DataSource,
            ProcessingRun.source_id == DataSource.id
        )
        .order_by(
            ProcessingRun.started_at.desc()
        )
        .limit(limit)
    )

    results = db.execute(statement).all()

    return [
        {
            "run_id": run.id,
            "scenario": run.scenario,
            "status": run.status,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "data_origin": origin
        }
        for run, origin in results
    ]


@router.get("/runs/{run_id}/observations")
def get_observations(
    run_id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):

    run = db.get(ProcessingRun, run_id)

    if run is None:

        raise HTTPException(
            status_code=404,
            detail="Processing run not found"
        )

    source = db.get(
        DataSource,
        run.source_id
    )

    statement = (
        select(
            TrafficObservation,
            RoadSegment.edge_id
        )
        .outerjoin(
            RoadSegment,
            TrafficObservation.road_segment_id
            == RoadSegment.id
        )
        .where(
            TrafficObservation.run_id == run_id
        )
        .order_by(
            TrafficObservation.simulation_time.desc(),
            TrafficObservation.id.desc()
        )
        .offset(offset)
        .limit(limit)
    )

    results = db.execute(statement).all()

    return {
        "run_id": run_id,
        "data_origin": source.data_origin,
        "offset": offset,
        "limit": limit,
        "observations": [
            {
                "id": observation.id,
                "edge_id": edge_id,
                "simulation_time":
                    observation.simulation_time,
                "vehicle_count":
                    observation.vehicle_count,
                "average_speed_kmh":
                    observation.average_speed_kmh,
                "occupancy":
                    observation.occupancy,
                "stopped_vehicles":
                    observation.stopped_vehicles,
                "congestion_index":
                    observation.congestion_index,
                "validation_status":
                    observation.validation_status,
                "recorded_at":
                    observation.recorded_at
            }
            for observation, edge_id in results
        ]
    }
