from fastapi import (
    APIRouter,
    HTTPException,
    Query,
)

from app.schemas.routing import RoutesResponse

from app.services.routing_service import (
    routing_service,
    RoutingUnavailableError,
    RouteNotFoundError,
)


router = APIRouter(
    prefix="/api",
    tags=["Routing"],
)


@router.get(
    "/routes",
    response_model=RoutesResponse,
    responses={
        404: {
            "description": "No route found"
        },
        502: {
            "description": "Routing service unavailable"
        },
    },
)
async def get_routes(
    start_lat: float = Query(ge=-90, le=90),
    start_lng: float = Query(ge=-180, le=180),
    end_lat: float = Query(ge=-90, le=90),
    end_lng: float = Query(ge=-180, le=180),
):

    try:

        routes = await routing_service.get_routes(
            start_lat=start_lat,
            start_lng=start_lng,
            end_lat=end_lat,
            end_lng=end_lng,
        )

    except RoutingUnavailableError as exc:

        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except RouteNotFoundError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    return {"routes": routes}