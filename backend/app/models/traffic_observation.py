
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Integer,
    Float,
    String,
    DateTime,
    ForeignKey,
    Uuid,
    CheckConstraint,
    UniqueConstraint,
    Index,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TrafficObservation(Base):

    __tablename__ = "traffic_observations"

    __table_args__ = (
        CheckConstraint(
            "congestion_index BETWEEN 0 AND 1",
            name="ck_congestion_range"
        ),
        CheckConstraint(
            "vehicle_count >= 0",
            name="ck_vehicle_count"
        ),
        CheckConstraint(
            "occupancy BETWEEN 0 AND 100",
            name="ck_occupancy_range"
        ),
        CheckConstraint(
            "average_speed_kmh >= 0",
            name="ck_average_speed"
        ),
        CheckConstraint(
            "stopped_vehicles BETWEEN 0 AND vehicle_count",
            name="ck_stopped_vehicles"
        ),
        CheckConstraint(
            "simulation_time >= 0",
            name="ck_simulation_time"
        ),
        CheckConstraint(
            "validation_status IN "
            "('pending', 'validated', 'rejected')",
            name="ck_validation_status"
        ),
        UniqueConstraint(
            "run_id",
            "road_segment_id",
            "simulation_time",
            name="uq_simulation_observation"
        ),
        Index(
            "ix_observation_segment_time",
            "road_segment_id",
            "observed_at"
        )
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True
    )

    road_segment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("road_segments.id"),
        nullable=True
    )

    run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("processing_runs.id"),
        nullable=False,
        index=True
    )

    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    simulation_time: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    vehicle_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    average_speed_kmh: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    occupancy: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    stopped_vehicles: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    congestion_index: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    validation_status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False
    )
