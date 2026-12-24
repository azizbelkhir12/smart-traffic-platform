
import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.schemas.vision import (
    VisionRunResponse,
    VisionObservationsResponse,
    VisionSegmentResponse,
)

from app.services.vision_query_service import (
    vision_query_service,
    VisionRunNotFoundError,
)

from app.services.vision_persistence_service import (
    vision_persistence_service,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/vision",
    tags=["Computer Vision"],
)


# 1. List computer vision runs

@router.get(
    "/runs",
    response_model=list[VisionRunResponse],
)
def get_runs(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):

    return vision_query_service.get_runs(
        db,
        offset,
        limit,
    )


# 2. Retrieve a specific computer vision run

@router.get(
    "/runs/{run_id}",
    response_model=VisionRunResponse,
    responses={
        404: {
            "description": "Computer vision run not found"
        }
    },
)
def get_run(
    run_id: UUID,
    db: Session = Depends(get_db),
):

    try:

        return vision_query_service.get_run(
            db,
            run_id,
        )

    except VisionRunNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


# 3. Retrieve paginated traffic observations

@router.get(
    "/runs/{run_id}/observations",
    response_model=VisionObservationsResponse,
    responses={
        404: {
            "description": "Computer vision run not found"
        }
    },
)
def get_observations(
    run_id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    edge_id: str | None = Query(
        None,
        max_length=255,
    ),
    db: Session = Depends(get_db),
):

    try:

        return vision_query_service.get_observations(
            db=db,
            run_id=run_id,
            offset=offset,
            limit=limit,
            edge_id=edge_id,
        )

    except VisionRunNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


# 4. Retrieve road segment statistics

@router.get(
    "/runs/{run_id}/segments",
    response_model=list[VisionSegmentResponse],
    responses={
        404: {
            "description": "Computer vision run not found"
        }
    },
)
def get_segments(
    run_id: UUID,
    db: Session = Depends(get_db),
):

    try:

        return vision_query_service.get_segments(
            db,
            run_id,
        )

    except VisionRunNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


# 5. Retrieve the road network as GeoJSON

@router.get(
    "/runs/{run_id}/network",
    responses={
        404: {
            "description": "Computer vision run not found"
        }
    },
)
def get_network(
    run_id: UUID,
    db: Session = Depends(get_db),
):

    try:

        return vision_query_service.get_network(
            db,
            run_id,
        )

    except VisionRunNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


# 6. Persist computer vision results in PostgreSQL

@router.post(
    "/runs/{run_id}/persist",
    responses={
        404: {
            "description": "Vision result files not found"
        },
        422: {
            "description": "Invalid or inconsistent vision results"
        },
        500: {
            "description": "Vision persistence failed"
        },
    },
)
def persist_results(run_id: UUID):

    try:

        return vision_persistence_service.persist(
            str(run_id)
        )

    except FileNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail="Vision result files not found",
        ) from exc

    except (ValueError, KeyError) as exc:

        logger.warning(
            "Invalid vision results for run %s",
            run_id,
            exc_info=True,
        )

        raise HTTPException(
            status_code=422,
            detail="Invalid or inconsistent vision results",
        ) from exc

    except Exception as exc:

        logger.exception(
            "Vision persistence failed for run %s",
            run_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Vision persistence failed",
        ) from exc
