from uuid import UUID

from pydantic import BaseModel, Field


class LiveJourneyPlanRequest(BaseModel):

    start_lat: float = Field(ge=-90, le=90)
    start_lng: float = Field(ge=-180, le=180)

    end_lat: float = Field(ge=-90, le=90)
    end_lng: float = Field(ge=-180, le=180)


class JourneyPlanRequest(LiveJourneyPlanRequest):

    run_id: UUID

    simulation_time: float = Field(
        ge=0,
        allow_inf_nan=False,
    )


class JourneyReevaluationRequest(BaseModel):

    journey_id: UUID


class RouteTrafficResponse(BaseModel):

    congestion_score: float | None

    congestion_level: str | None

    coverage_percentage: float

    eligible_for_recommendation: bool


class JourneyRouteResponse(BaseModel):

    id: int

    rank: int | None

    recommended: bool

    distance: float

    duration: float | None

    coordinates: list[list[float]]

    traffic: RouteTrafficResponse


class SnappedLocationResponse(BaseModel):

    snapped_latitude: float

    snapped_longitude: float

    distance_m: float


class JourneyPlanResponse(BaseModel):

    routing_engine: str

    journey_id: UUID | None = None

    run_id: UUID

    scenario: str

    simulation_time: float

    snapshot_source: str = "historical"

    data_origin: str

    acquisition_method: str

    ranking_criterion: str

    recommendation_status: str

    recommendation_reason: str

    route_count: int

    recommended_route_id: int | None

    preferred_route_id: int | None = None

    equally_congested_route_ids: list[int] = Field(
        default_factory=list
    )

    selected_departure: SnappedLocationResponse | None = None

    selected_destination: SnappedLocationResponse | None = None

    routes: list[JourneyRouteResponse]

    # Dynamic route reevaluation fields.

    previous_simulation_time: float | None = None

    previous_recommended_route_id: int | None = None

    recommendation_changed: bool = False

    reevaluation_method: str | None = None

    pathfinding_executed: bool | None = None

    reevaluation_time_ms: float | None = None