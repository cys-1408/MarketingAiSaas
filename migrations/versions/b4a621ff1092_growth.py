"""Tenant-local provider identities, event inbox and merchant decisions."""

from alembic import op
import sqlalchemy as sa

revision = "b4a621ff1092"
down_revision = "f3ce8ddd6aa5"
tables = (
    "payment_connections",
    "payment_orders",
    "payment_transactions",
    "payment_refunds",
    "payment_events",
    "payment_links",
    "action_executions",
    "growth_recommendations",
    "growth_experiments",
)


def upgrade():
    for name in tables:
        op.create_table(
            name,
            sa.Column("id", sa.String, primary_key=True),
            sa.Column("w", sa.String, sa.ForeignKey("workspaces.id"), nullable=False),
            sa.Column("at", sa.Float),
            sa.Column("data", sa.JSON),
            sa.Column("ref", sa.String, nullable=False),
            sa.Column("status", sa.String, nullable=False),
            sa.UniqueConstraint("w", "ref"),
        )
        op.create_index("ix_" + name + "_w", name, ["w"])


def downgrade():
    for name in reversed(tables):
        op.drop_table(name)
