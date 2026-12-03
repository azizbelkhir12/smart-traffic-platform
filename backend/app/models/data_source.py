
from sqlalchemy import (
    Integer,
    String,
    Text,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DataSource(Base):

    __tablename__ = "data_sources"

    __table_args__ = (
        CheckConstraint(
            "data_origin IN ('real', 'simulated')",
            name="ck_source_origin"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    source_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    data_origin: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    file_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )
