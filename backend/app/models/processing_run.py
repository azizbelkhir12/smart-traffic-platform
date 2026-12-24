
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Integer,
    String,
    DateTime,
    ForeignKey,
    Uuid,
    Text,
    func,
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ProcessingRun(Base):

    __tablename__ = "processing_runs"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    source_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("data_sources.id"),
        nullable=False,
    )

    scenario: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    camera_id: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    source_recording_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="starting",
        nullable=False,
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
