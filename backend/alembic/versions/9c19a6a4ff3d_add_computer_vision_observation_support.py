
"""add computer vision observation support

Revision ID: 9c19a6a4ff3d
Revises: c9b68b44f071
Create Date: 2026-12-22 19:21:31.347909
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c19a6a4ff3d"

down_revision: Union[str, Sequence[str], None] = (
    "c9b68b44f071"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # Data source

    op.add_column(
        "data_sources",
        sa.Column(
            "acquisition_method",
            sa.String(length=30),
            server_default="traci",
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_acquisition_method",
        "data_sources",
        "acquisition_method IN "
        "('traci', 'computer_vision')",
    )

    # Processing run

    op.add_column(
        "processing_runs",
        sa.Column(
            "camera_id",
            sa.String(length=50),
            nullable=True,
        ),
    )

    op.add_column(
        "processing_runs",
        sa.Column(
            "source_recording_id",
            sa.Uuid(),
            nullable=True,
        ),
    )

    # Traffic observations

    op.add_column(
        "traffic_observations",
        sa.Column(
            "video_timestamp_seconds",
            sa.Float(),
            nullable=True,
        ),
    )

    op.add_column(
        "traffic_observations",
        sa.Column(
            "speed_measurement_count",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.add_column(
        "traffic_observations",
        sa.Column(
            "observation_scope",
            sa.String(length=40),
            server_default="full_edge",
            nullable=False,
        ),
    )

    op.add_column(
        "traffic_observations",
        sa.Column(
            "occupancy_method",
            sa.String(length=40),
            server_default="sumo_lane_occupancy",
            nullable=False,
        ),
    )

    op.alter_column(
        "traffic_observations",
        "congestion_index",
        existing_type=sa.DOUBLE_PRECISION(
            precision=53
        ),
        nullable=True,
    )

    # New validation constraints

    op.create_check_constraint(
        "ck_observation_scope",
        "traffic_observations",
        "observation_scope IN "
        "('full_edge', 'camera_visible_segment')",
    )

    op.create_check_constraint(
        "ck_occupancy_method",
        "traffic_observations",
        "occupancy_method IN "
        "('sumo_lane_occupancy', "
        "'bbox_visible_segment_area')",
    )

    op.create_check_constraint(
        "ck_speed_measurement_count",
        "traffic_observations",
        "speed_measurement_count BETWEEN "
        "0 AND vehicle_count",
    )

    op.create_check_constraint(
        "ck_video_timestamp",
        "traffic_observations",
        "video_timestamp_seconds >= 0",
    )

    # Prevent duplicate observations

    op.create_unique_constraint(
        "uq_video_observation",
        "traffic_observations",
        [
            "run_id",
            "road_segment_id",
            "video_timestamp_seconds",
        ],
    )


def downgrade() -> None:

    # Prevent an unsafe downgrade when NULL
    # congestion observations already exist.

    connection = op.get_bind()

    null_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) "
            "FROM traffic_observations "
            "WHERE congestion_index IS NULL"
        )
    ).scalar_one()

    if null_count > 0:
        raise RuntimeError(
            "Cannot downgrade: NULL congestion "
            "observations exist."
        )

    op.drop_constraint(
        "uq_video_observation",
        "traffic_observations",
        type_="unique",
    )

    op.drop_constraint(
        "ck_video_timestamp",
        "traffic_observations",
        type_="check",
    )

    op.drop_constraint(
        "ck_speed_measurement_count",
        "traffic_observations",
        type_="check",
    )

    op.drop_constraint(
        "ck_occupancy_method",
        "traffic_observations",
        type_="check",
    )

    op.drop_constraint(
        "ck_observation_scope",
        "traffic_observations",
        type_="check",
    )

    op.alter_column(
        "traffic_observations",
        "congestion_index",
        existing_type=sa.DOUBLE_PRECISION(
            precision=53
        ),
        nullable=False,
    )

    op.drop_column(
        "traffic_observations",
        "occupancy_method",
    )

    op.drop_column(
        "traffic_observations",
        "observation_scope",
    )

    op.drop_column(
        "traffic_observations",
        "speed_measurement_count",
    )

    op.drop_column(
        "traffic_observations",
        "video_timestamp_seconds",
    )

    op.drop_column(
        "processing_runs",
        "source_recording_id",
    )

    op.drop_column(
        "processing_runs",
        "camera_id",
    )

    op.drop_constraint(
        "ck_acquisition_method",
        "data_sources",
        type_="check",
    )

    op.drop_column(
        "data_sources",
        "acquisition_method",
    )
