"""Identity accounts, sessions, recovery limits and vault metadata."""

import sqlalchemy as sa
from alembic import op

revision = "identity_0002"
down_revision = "identity_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("login", sa.String(64), nullable=False),
        sa.Column("login_key", sa.String(256), nullable=False, unique=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False, server_default=""),
        sa.Column("restriction_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("manually_blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blocked_until", sa.DateTime(timezone=True)),
        sa.Column("failed_password_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_recovery_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("role IN ('owner','manager','master')", name="account_role"),
        sa.CheckConstraint("(role = 'owner') = (login_key = 'admin')", name="account_owner_admin"),
        sa.CheckConstraint(
            "role != 'owner' OR (login = 'ADMIN' AND NOT manually_blocked)", name="owner_fixed"
        ),
    )
    op.create_index(
        "one_owner", "accounts", ["role"], unique=True, postgresql_where=sa.text("role = 'owner'")
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('session','setup')", name="session_kind"),
    )
    op.create_index("ix_sessions_account_id", "sessions", ["account_id"])
    op.create_table(
        "recovery_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recovery_events_account_id", "recovery_events", ["account_id"])
    op.create_index("ix_recovery_events_occurred_at", "recovery_events", ["occurred_at"])
    op.create_table(
        "vault_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("installation_id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("phrase_hash", sa.String(256), nullable=False, server_default=""),
        sa.Column("failed_unlock_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unlock_blocked_until", sa.DateTime(timezone=True)),
        sa.CheckConstraint("id = 1", name="singleton_vault"),
    )


def downgrade() -> None:
    raise RuntimeError(
        "Destructive account downgrade requires an explicit, separately reviewed migration"
    )
