"""${message}"""
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = None
depends_on = None


def upgrade() -> None:
    """마이그레이션 적용."""


def downgrade() -> None:
    """마이그레이션 되돌리기."""
