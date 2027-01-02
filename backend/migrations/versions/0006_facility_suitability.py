"""Add explicit operational suitability metadata.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    access_type = sa.Column("access_type", sa.String(15), nullable=False, server_default="unknown")
    accessible = sa.Column("accessible", sa.Boolean(), nullable=True)
    parking_category = sa.Column("parking_category", sa.String(50), nullable=True)
    access_check = "access_type IN ('unknown','public','permit_required','private')"

    if op.get_bind().dialect.name == "postgresql":
        # One native ALTER acquires the facilities lock once. On PostgreSQL 11+
        # the constant default is stored as metadata rather than rewriting rows.
        op.execute("""
            ALTER TABLE facilities
                ADD COLUMN access_type VARCHAR(15) DEFAULT 'unknown' NOT NULL,
                ADD COLUMN accessible BOOLEAN,
                ADD COLUMN parking_category VARCHAR(50),
                ADD CONSTRAINT ck_facility_access
                    CHECK (access_type IN ('unknown','public','permit_required','private'))
        """)
    else:
        # SQLite cannot add a table check constraint directly.
        with op.batch_alter_table("facilities") as batch:
            batch.add_column(access_type)
            batch.add_column(accessible)
            batch.add_column(parking_category)
            batch.create_check_constraint("ck_facility_access", access_check)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            ALTER TABLE facilities
                DROP CONSTRAINT ck_facility_access,
                DROP COLUMN parking_category,
                DROP COLUMN accessible,
                DROP COLUMN access_type
        """)
    else:
        with op.batch_alter_table("facilities") as batch:
            batch.drop_constraint("ck_facility_access", type_="check")
            batch.drop_column("parking_category")
            batch.drop_column("accessible")
            batch.drop_column("access_type")
