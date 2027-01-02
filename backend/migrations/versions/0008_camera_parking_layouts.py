"""Add persistent administrator-configured camera parking layouts.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "camera_parking_layouts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.Integer(), nullable=False),
        sa.Column("reference_width", sa.Integer(), nullable=False),
        sa.Column("reference_height", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reference_frame", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("reference_width > 0 AND reference_height > 0", name="ck_camera_layout_dimensions"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("camera_id", name="uq_camera_parking_layout_camera"),
    )
    op.create_table(
        "camera_parking_bays",
        sa.Column("bay_id", sa.String(length=36), nullable=False),
        sa.Column("layout_id", sa.String(length=36), nullable=False),
        sa.Column("polygon", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["layout_id"], ["camera_parking_layouts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("bay_id"),
        sa.UniqueConstraint("layout_id", "bay_id", name="uq_camera_layout_bay_id"),
    )
    op.create_index("ix_camera_parking_bays_layout_id", "camera_parking_bays", ["layout_id"])


def downgrade():
    op.drop_index("ix_camera_parking_bays_layout_id", table_name="camera_parking_bays")
    op.drop_table("camera_parking_bays")
    op.drop_table("camera_parking_layouts")
