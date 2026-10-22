"""Read-only appointment model and concurrency-safe interval integrity."""

import sqlalchemy as sa
from alembic import op

revision = "salon_0002"
down_revision = "salon_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "master_refs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("identity_id", sa.Uuid(), nullable=False, unique=True),
    )
    op.create_table(
        "appointments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("master_ref", sa.BigInteger(), sa.ForeignKey("master_refs.id"), nullable=False),
        sa.Column("client_name", sa.String(100), nullable=False),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="positive_interval"),
        sa.CheckConstraint("length(trim(client_name)) > 0", name="client_name_not_blank"),
        sa.CheckConstraint("length(trim(service_name)) > 0", name="service_name_not_blank"),
    )
    op.create_index("ix_appointments_master_ref", "appointments", ["master_ref"])
    op.create_index("ix_appointments_starts_at", "appointments", ["starts_at"])
    op.execute(
        "ALTER TABLE appointments ADD CONSTRAINT no_master_overlap EXCLUDE USING gist "
        "(int8range(master_ref, master_ref, '[]') WITH &&, "
        "tstzrange(starts_at, ends_at, '[)') WITH &&)"
    )


def downgrade() -> None:
    op.drop_table("appointments")
    op.drop_table("master_refs")
