
from sqlalchemy import (
    Integer,
    String,
    Float,
    UniqueConstraint,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column
from geoalchemy2 import Geometry

from app.core.database import Base


class RoadSegment(Base):

    __tablename__ = "road_segments"

    __table_args__ = (
        UniqueConstraint(
            "network_id",
            "edge_id",
            name="uq_network_edge"
        ),
        CheckConstraint(
            "length_m > 0",
            name="ck_segment_length"
        ),
        CheckConstraint(
            "reference_speed_kmh > 0",
            name="ck_segment_speed"
        )
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    network_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    edge_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    length_m: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    reference_speed_kmh: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    geometry = mapped_column(
        Geometry(
            geometry_type="LINESTRING",
            srid=4326,
            spatial_index=True
        ),
        nullable=False
    )
