from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.schemas.journey_schema import (
    JourneyPlanRequest,
    JourneyPlanResponse,
)

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.journey_planning_service import (
    journey_planning_service,
)

from app.services.route_geometry_service import (
    route_geometry_service,
)

from app.services.travel_duration_service import (
    travel_duration_service,
)


router = APIRouter(
    prefix="/api/journeys",
    tags=["Journey Planning"],
)


@router.post(
    "/plan",
    response_model=JourneyPlanResponse,
)
def plan_journey(
    request: JourneyPlanRequest,
    db: Session = Depends(get_db),
):

    # 1. Load traffic snapshot.

    try:
        snapshot = congestion_snapshot_service.load_snapshot(
            db=db,
            run_id=request.run_id,
            simulation_time=request.simulation_time,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    # 2. Generate and rank itineraries.

    result = journey_planning_service.plan_with_snapshot(
        start_lat=request.start_lat,
        start_lng=request.start_lng,
        end_lat=request.end_lat,
        end_lng=request.end_lng,
        snapshot=snapshot,
    )

    # 3. Handle unavailable itineraries.

    if not result["routes"]:
        return result

    # 4. Generate GPS geometry.

    result = route_geometry_service.enrich_recommendation(
        result
    )

    # 5. Estimate travel duration.

    result = travel_duration_service.enrich_recommendation(
        result=result,
        snapshot=snapshot,
    )

    return result