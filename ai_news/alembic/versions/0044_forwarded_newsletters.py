"""Store authenticated newsletter forwards separately from maintainer tips."""
import sqlalchemy as sa
from alembic import op

revision = '0044_forwarded_newsletters'
down_revision = '0043_comment_notices'
branch_labels = None
depends_on = None


def _schema():
    return None if op.get_bind().dialect.name == 'sqlite' else 'ai_news'


def upgrade():
    schema = _schema()
    op.create_table('forwarded_newsletters',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('fingerprint', sa.String(64), nullable=False, unique=True),
        sa.Column('sender', sa.String(320), nullable=False),
        sa.Column('subject', sa.String(500)),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True)),
        sa.Column('result', sa.JSON()), schema=schema)
    op.create_index('ix_forwarded_newsletters_consumed_at', 'forwarded_newsletters', ['consumed_at'], schema=schema)


def downgrade():
    op.drop_index('ix_forwarded_newsletters_consumed_at', table_name='forwarded_newsletters', schema=_schema())
    op.drop_table('forwarded_newsletters', schema=_schema())
