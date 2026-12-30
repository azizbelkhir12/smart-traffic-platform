from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.schemas.journey_schema import (
    JourneyPlanRequest,
    LiveJourneyPlanRequest,
    JourneyPlanResponse,
    JourneyReevaluationRequest,
)

from app.services.congestion_snapshot_service import (
    congestion_snapshot_service,
)

from app.services.live_traffic_snapshot_service import (
    live_traffic_snapshot_service,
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

from app.services.journey_storage_service import (
    journey_storage_service,
)

from app.services.route_reevaluation_service import (
    route_reevaluation_service,
)


router = APIRouter(
    prefix="/api/journeys",
    tags=["Journey Planning"],
)


# Shared journey calculation.

def build_journey(
    request,
    snapshot,
    snapshot_source,
):

    result = journey_planning_service.plan_with_snapshot(
        start_lat=request.start_lat,
        start_lng=request.start_lng,
        end_lat=request.end_lat,
        end_lng=request.end_lng,
        snapshot=snapshot,
    )

    result["snapshot_source"] = snapshot_source

    result["network_id"] = snapshot["network_id"]

    result["pathfinding_executed"] = True

    if not result["routes"]:

        result["pathfinding_executed"] = None

        return result

    result = route_geometry_service.enrich_recommendation(
        result
    )

    result = travel_duration_service.enrich_recommendation(
        result=result,
        snapshot=snapshot,
    )

    return result


# Historical journey planning.

@router.post(
    "/plan",
    response_model=JourneyPlanResponse,
)
def plan_journey(
    request: JourneyPlanRequest,
    db: Session = Depends(get_db),
):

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

    return build_journey(
        request=request,
        snapshot=snapshot,
        snapshot_source="historical",
    )


# Initial live journey planning.

@router.post(
    "/plan/live",
    response_model=JourneyPlanResponse,
)
def plan_live_journey(
    request: LiveJourneyPlanRequest,
):

    try:

        snapshot = (
            live_traffic_snapshot_service.get_snapshot()
        )

    except ValueError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    result = build_journey(
        request=request,
        snapshot=snapshot,
        snapshot_source="live",
    )

    if result["routes"]:

        journey_id = journey_storage_service.save(
            result
        )

        result["journey_id"] = journey_id

    return result


# Live reevaluation of existing routes.

@router.post(
    "/reevaluate/live",
    response_model=JourneyPlanResponse,
)
def reevaluate_live_journey(
    request: JourneyReevaluationRequest,
):

    journey_id = str(request.journey_id)

    # Retrieve the original journey.

    try:

        previous_result = journey_storage_service.get(
            journey_id
        )

    except ValueError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    # Retrieve the latest live traffic snapshot.

    try:

        snapshot = (
            live_traffic_snapshot_service.get_snapshot()
        )

    except ValueError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    # Reevaluate the existing itineraries.

    try:

        result = (
            route_reevaluation_service
            .reevaluate_with_snapshot(
                previous_result=previous_result,
                snapshot=snapshot,
            )
        )

        journey_storage_service.update(
            journey_id=journey_id,
            result=result,
            expected_previous=previous_result,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return result


# Delete a journey when it is no longer needed.

@router.delete("/{journey_id}")
def delete_journey(
    journey_id: UUID,
):

    journey_storage_service.delete(
        journey_id
    )

    return {
        "journey_id": str(journey_id),
        "status": "deleted",
    }