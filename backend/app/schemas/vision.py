
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class VisionRunResponse(BaseModel):

    run_id: UUID
    source_recording_id: UUID | None
    scenario: str | None
    camera_id: str | None
    status: str
    data_origin: str
    acquisition_method: str
    started_at: datetime
    finished_at: datetime | None
    error: str | None


class VisionObservationResponse(BaseModel):

    id: int
    road_segment_id: int
    edge_id: str
    video_timestamp_seconds: float
    vehicle_count: int
    average_speed_kmh: float | None
    speed_measurement_count: int | None
    occupancy: float | None
    stopped_vehicles: int | None
    congestion_index: float | None
    congestion_level: str
    observation_scope: str
    occupancy_method: str
    validation_status: str
    recorded_at: datetime


class VisionObservationsResponse(BaseModel):

    run_id: UUID
    data_origin: str
    acquisition_method: str
    offset: int
    limit: int
    total: int
    observations: list[VisionObservationResponse]


class VisionSegmentResponse(BaseModel):

    road_segment_id: int
    edge_id: str
    name: str | None
    reference_speed_kmh: float

    total_observations: int
    valid_observations: int
    unavailable_observations: int

    average_vehicle_count: float
    average_speed_kmh: float | None
    average_occupancy: float | None
    average_congestion: float | None

    congestion_level: str
    observation_scope: str
    occupancy_method: str
